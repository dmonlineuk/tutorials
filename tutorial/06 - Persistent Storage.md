# Persistent Storage

In lesson 05, our API wrote a name to `/data` in an `emptyDir` volume. The name
survived a container restart within the Pod, but disappeared when we replaced
the Pod. Now we will give the same API storage that can outlive a Pod, and
repeat the experiment.

We will use k3s and its `local-path` StorageClass. The Kubernetes resources
also apply to other distributions, but their storage configuration and
behaviour may differ. This exercise demonstrates persistence across Pod
replacement, not storage that is automatically replicated across nodes. An
optional exercise later uses an existing NFS-backed StorageClass instead.

## What are PVs, PVCs and StorageClasses?

- A **PersistentVolume** (PV) represents storage available to the cluster.
  Its lifecycle is independent of an individual Pod.
- A **PersistentVolumeClaim** (PVC) is a namespaced request for storage. It
  specifies requirements such as size and access mode. A Pod uses the claim
  as a volume.
- A **StorageClass** describes a type of storage and how it can be
  provisioned. With dynamic provisioning, a provisioner can create a PV for
  a claim instead of an administrator creating the PV in advance.

Once bound, a PVC and PV have an exclusive one-to-one relationship. A Pod
mounts the PVC; it does not need to know the PV's backing path. Removing the
Pod does not remove its PVC. Removing the PVC, however, can lead to deletion
of the PV and its data, depending on its reclaim policy.

## Before we start

You will need:

- The lesson 05 API image available to the k3s nodes, either imported on the
  eligible nodes or pullable from a registry configured for your cluster.
- A running k3s cluster with `kubectl` configured, and permission to create a
  namespace, PVC and Pod, and inspect StorageClasses and PVs.
- `curl` on the machine from which you will test the API.
- A working `local-path` StorageClass and provisioner, with available space on
  an eligible node. The image must be available on the node selected for the
  Pod.

As in lesson 05, use `k3s kubectl` instead if that is how you access your
cluster. First check your context, nodes and storage:

```bash
kubectl config current-context
kubectl get nodes
kubectl get storageclass
kubectl get storageclass local-path -o yaml
```

Confirm the context is the intended cluster. The final command shows details
including the provisioner, reclaim policy and `volumeBindingMode`. K3s
normally includes `local-path`, but installations can be customised. If it is
missing or not working, stop and ask your cluster administrator. You can use
another suitable dynamically provisioned StorageClass by changing
`storageClassName` in the PVC below, but check its access modes, costs,
reclaim policy and storage behaviour first. We will not change the cluster's
default StorageClass.

We will use a separate namespace so this lesson does not alter the previous
Pod:

```bash
kubectl create namespace hello-storage-tutorial
```

If that namespace already exists, do not assume it is empty or belongs to
this lesson. Choose a different unused name and substitute it in all
commands below. We will not change your current namespace or context.

## Request storage

Create `hello-pvc.yaml` in a directory of your choice. A copy is available
in [the lesson source directory](../src/06%20-%20Persistent%20Storage/hello-pvc.yaml).

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: hello-data
spec:
  storageClassName: local-path
  accessModes:
    - ReadWriteOnce
  resources:
    requests:
      storage: 128Mi
```

`storageClassName` selects the class explicitly. `128Mi` is a storage request,
not necessarily an enforced filesystem quota: the local-path provisioner
does not enforce the requested capacity limit. Available filesystem space and
any separately configured quotas still matter.

`ReadWriteOnce` requests read-write mounting by a single node. It does **not**
mean only one Pod can access the volume: multiple Pods on that node may be
able to mount it. This lesson uses just one Pod and does not rely on
concurrent writers.

Create the claim and inspect it:

```bash
kubectl apply -n hello-storage-tutorial -f hello-pvc.yaml
kubectl get pvc -n hello-storage-tutorial
kubectl describe pvc hello-data -n hello-storage-tutorial
```

If the class uses `WaitForFirstConsumer`, the PVC may remain `Pending` until
a Pod using it is created and a node is selected for scheduling. That is
expected; do not wait for `Bound` before creating the Pod. Provisioning can
then take the selected node into account.

## Mount the claim in a Pod

Create `hello-pod.yaml` in the same directory. A copy is available in
[the lesson source directory](../src/06%20-%20Persistent%20Storage/hello-pod.yaml).
This example uses the imported image name from lesson 05:

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: hello-api
spec:
  containers:
    - name: hello-api
      image: lesson.local/hello-api:0.2.0
      imagePullPolicy: IfNotPresent
      ports:
        - containerPort: 8000
      volumeMounts:
        - name: hello-data
          mountPath: /data
  volumes:
    - name: hello-data
      persistentVolumeClaim:
        claimName: hello-data
```

The container still sees `/data`, but the Pod's volume now refers to the PVC
instead of `emptyDir`. The claim must exist in the same namespace as the Pod.
This is a new volume: it does not contain data from lesson 05 or a Podman
volume.

If using a registry, replace the image with the reference reachable from your
k3s nodes, as in lesson 05. If your cluster uses an image pull Secret, it must
exist in `hello-storage-tutorial` and be referenced in this Pod's `spec`;
Secrets in the previous namespace are not available here. Do not expose this
unauthenticated API publicly.

Create the Pod, inspect the claim and wait for the Pod to become ready:

```bash
kubectl apply -n hello-storage-tutorial -f hello-pod.yaml
kubectl wait -n hello-storage-tutorial \
  --for=condition=Ready \
  pod/hello-api \
  --timeout=120s
kubectl get pvc -n hello-storage-tutorial
kubectl get pods -n hello-storage-tutorial -o wide
```

After provisioning, the PVC should show `Bound`. Its `VOLUME` column names
the PV; the Pod's `NODE` column shows where the Pod runs. Inspect the claim,
then substitute that PV name below:

```bash
kubectl describe pvc hello-data -n hello-storage-tutorial
kubectl describe pv PV_NAME
```

PVs are cluster-scoped, so the second command has no namespace. Look for the
PV's capacity, reclaim policy and node affinity, where present. With the
usual k3s local-path configuration, the PV is tied to the selected node.

If the Pod does not become ready or the claim remains pending after the Pod
is created, inspect the events:

```bash
kubectl describe pvc hello-data -n hello-storage-tutorial
kubectl describe pod hello-api -n hello-storage-tutorial
```

Check the StorageClass, provisioner, node availability and image access.
`ImagePullBackOff` indicates an image pull problem rather than necessarily a
storage problem. Ask your cluster administrator for help if needed.

## Write a name

In one terminal, start port-forwarding and leave it running:

```bash
kubectl port-forward -n hello-storage-tutorial \
  --address 127.0.0.1 \
  pod/hello-api 18080:8000
```

Wait for the `Forwarding from 127.0.0.1:18080` message. If the port is in
use, choose another local port and adjust the commands below. In a second
terminal on the same machine, check the fresh volume and write a name:

```bash
curl http://127.0.0.1:18080/

curl -X POST \
  -H 'Content-Type: application/json' \
  -d '{"name":"Alex"}' \
  http://127.0.0.1:18080/

curl http://127.0.0.1:18080/
```

The first response should be `{"message": "Hello, Unknown!"}`. The POST and
the following GET should return `{"message": "Hello, Alex!"}`. The API has
written `Alex` to `/data/name.txt` on the claimed volume.

## Replace the Pod

Stop the port-forward with `Ctrl+C` in its terminal. Delete **only the Pod**,
then recreate it using the same PVC:

```bash
kubectl delete pod hello-api -n hello-storage-tutorial
kubectl get pvc -n hello-storage-tutorial
kubectl apply -n hello-storage-tutorial -f hello-pod.yaml
kubectl wait -n hello-storage-tutorial \
  --for=condition=Ready \
  pod/hello-api \
  --timeout=120s
kubectl get pods -n hello-storage-tutorial -o wide
```

Start the port-forward again:

```bash
kubectl port-forward -n hello-storage-tutorial \
  --address 127.0.0.1 \
  pod/hello-api 18080:8000
```

After it starts forwarding, run this from the second terminal:

```bash
curl http://127.0.0.1:18080/
```

The response should still be `{"message": "Hello, Alex!"}`. The old Pod was
deleted, but the PVC and its storage remained. The new Pod mounted the same
claim. Compare this with lesson 05, where replacing the Pod also discarded
its `emptyDir`.

## What survives a node failure?

With the usual k3s local-path setup, the data lives on one node's filesystem.
The replacement Pod must use that node to access the existing local volume.
If the node is unavailable, the Pod may remain pending until it returns;
another node does not automatically receive a copy of the data. A highly
available k3s control plane or a private registry does not make this storage
highly available.

A PVC is also not a backup. Disk failure, accidental deletion or corruption
can still lose data. Backups and tested restores are separate requirements.
For node-failure resilience, investigate an appropriate replicated storage
system, such as Longhorn, or an external storage service suited to your
workload. Those alternatives have their own requirements and trade-offs and
are outside this lesson.

## Optional: Try an NFS-backed StorageClass

If you already have a working, dynamically provisioned NFS StorageClass,
you can repeat the persistence test with it. This example calls the class
`my-storageclass`; replace that placeholder with your own class name. Setting
up NFS, its provisioner and the StorageClass is outside this lesson. This
exercise uses a new PVC and Pod, leaving the local-path claim unchanged. It
does not copy the previously saved name to NFS.

Check the class and its provisioner, binding mode and reclaim policy:

```bash
kubectl get storageclass my-storageclass -o yaml
```

The output identifies the driver in `provisioner`, but a StorageClass does
**not** list the access modes it supports. Check the driver's documentation
for supported modes, or ask your storage administrator. For example,
`nfs.csi.k8s.io` identifies the [Kubernetes NFS CSI driver](https://github.com/kubernetes-csi/csi-driver-nfs);
the `ReadWriteOnce` claim below is a reasonable single-node request to try with
it. The class's `volumeBindingMode` and `reclaimPolicy` describe binding and
cleanup, not supported access modes.

Also confirm that the NFS export and its permissions allow the workload to
write, and that eligible nodes can reach and mount it with any required NFS
client support. Check how your provisioner handles requested capacity,
deletion and any charges. Ask your storage administrator if unsure; do not
change the cluster's default class.

Use the `hello-storage-tutorial` namespace if you created it for this lesson
and it still exists. If you already cleaned it up, create it again:

```bash
kubectl create namespace hello-storage-tutorial
```

Do not run that command if the namespace already exists. If it is not yours
or the names `hello-nfs-data` or `hello-nfs-api` are already in use, choose
an unused namespace or names and substitute them throughout this exercise.
Any required image pull Secret must also exist in the chosen namespace.

Create `hello-nfs-pvc.yaml`:

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: hello-nfs-data
spec:
  storageClassName: my-storageclass
  accessModes:
    - ReadWriteOnce
  resources:
    requests:
      storage: 128Mi
```

This requests a **separate** volume. The size is a request and may not be an
enforced quota; that depends on the NFS provisioner and storage configuration.
We use `ReadWriteOnce` for this single-Pod test. Some NFS storage classes also
support `ReadWriteMany`, but that does not make this application safe for
concurrent writers.

Create `hello-nfs-pod.yaml`:

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: hello-nfs-api
spec:
  containers:
    - name: hello-api
      image: lesson.local/hello-api:0.2.0
      imagePullPolicy: IfNotPresent
      ports:
        - containerPort: 8000
      volumeMounts:
        - name: hello-data
          mountPath: /data
  volumes:
    - name: hello-data
      persistentVolumeClaim:
        claimName: hello-nfs-data
```

As before, replace the image reference if using a registry and add an
`imagePullSecrets` entry under `spec` if required. The Pod mounts
`hello-nfs-data` at `/data`, rather than the local-path `hello-data` claim.

Create both resources, then wait for the Pod and inspect the claim:

```bash
kubectl create -n hello-storage-tutorial -f hello-nfs-pvc.yaml
kubectl create -n hello-storage-tutorial -f hello-nfs-pod.yaml
kubectl wait -n hello-storage-tutorial \
  --for=condition=Ready \
  pod/hello-nfs-api \
  --timeout=120s
kubectl get pvc -n hello-storage-tutorial
kubectl get pod hello-nfs-api -n hello-storage-tutorial -o wide
```

The new claim should become `Bound`. As with the earlier exercise,
`WaitForFirstConsumer` may leave it pending until a Pod needs it. If the Pod
does not become ready, inspect `kubectl describe pvc hello-nfs-data -n
hello-storage-tutorial` and `kubectl describe pod hello-nfs-api -n
hello-storage-tutorial`; check provisioning, NFS connectivity, mount and
write permissions, and image access. A bound claim and a successful
write-and-read test below verify this particular request works; they do not
list every access mode supported by the driver.

Stop any earlier port-forward, then forward this Pod in one terminal:

```bash
kubectl port-forward -n hello-storage-tutorial \
  --address 127.0.0.1 \
  pod/hello-nfs-api 18080:8000
```

After the forwarding message appears, use a second terminal on the same
machine:

```bash
curl http://127.0.0.1:18080/
curl -X POST \
  -H 'Content-Type: application/json' \
  -d '{"name":"Alex"}' \
  http://127.0.0.1:18080/
curl http://127.0.0.1:18080/
```

For a newly provisioned empty volume, the first response should be
`{"message": "Hello, Unknown!"}`; the POST and second GET should return
`{"message": "Hello, Alex!"}`. If the API returns a read or write error,
check `kubectl logs hello-nfs-api -n hello-storage-tutorial` and the NFS
permissions; a ready Pod does not guarantee that the application can write.
Stop the port-forward, then replace only the NFS-backed Pod:

```bash
kubectl delete pod hello-nfs-api -n hello-storage-tutorial
kubectl create -n hello-storage-tutorial -f hello-nfs-pod.yaml
kubectl wait -n hello-storage-tutorial \
  --for=condition=Ready \
  pod/hello-nfs-api \
  --timeout=120s
kubectl get pod hello-nfs-api -n hello-storage-tutorial -o wide
```

Restart the NFS Pod's port-forward using the command above and repeat the GET.
It should still return `{"message": "Hello, Alex!"}` because the PVC was not
deleted. NFS can make data accessible from different nodes, provided they can
mount the export and the storage and scheduling configuration permit it. This
test does not prove node failover, replication or backup: the NFS server and
network have their own availability and data-protection requirements.

When finished, stop the port-forward and remove only the NFS Pod if you want
to keep its claim and data:

```bash
kubectl delete -n hello-storage-tutorial -f hello-nfs-pod.yaml
```

Before deleting the NFS claim, inspect its bound PV and reclaim policy:

```bash
kubectl describe pvc hello-nfs-data -n hello-storage-tutorial
kubectl describe pv PV_NAME
```

Replace `PV_NAME` with the claim's volume name. The reclaim policy and
provisioner's configuration determine whether the NFS data is deleted,
retained or otherwise handled. Only if you no longer need the data and
understand that behaviour, delete the claim:

```bash
kubectl delete -n hello-storage-tutorial -f hello-nfs-pvc.yaml
```

Keep the namespace while either lesson's claim or other needed resources
remain; deleting the namespace also deletes its PVCs.

## Cleaning up

If you ran the local-path exercise and have not already removed its Pod, stop
its port-forward with `Ctrl+C`. To remove only that Pod and keep the data for
now:

```bash
kubectl delete -n hello-storage-tutorial -f hello-pod.yaml
```

Keep the PVC and namespace if you want to use the claim again. Recreating the
Pod with the same claim can access the stored name, provided the backing
storage is still available.

**Deleting the PVC can permanently delete the stored data.** First inspect
the bound PV's reclaim policy with `kubectl describe pv PV_NAME`. With
`Delete`, deleting the claim normally deletes the dynamically provisioned PV
and backing storage. With `Retain`, the PV and data require manual
administrative handling; deleting and recreating a claim does not
automatically reconnect it to that data. Other storage systems may have
additional cleanup behaviour.

If the local-path claim still exists, only delete it if you no longer need
the data and understand the reclaim policy:

```bash
kubectl delete -n hello-storage-tutorial -f hello-pvc.yaml
```

If you created the namespace solely for this lesson and no longer need
anything in it, you can then remove it:

```bash
kubectl delete namespace hello-storage-tutorial
```

Deleting a namespace also deletes its namespaced resources, including PVCs
and image pull Secrets. Do not delete it if it contains anything you want to
keep. Namespace deletion does not itself guarantee cleanup of retained PVs
or their backing storage.

## Looking ahead

In [lesson 07](./07%20-%20Deployments%20and%20Services.md), we use a
Deployment and a Service to explore Pod replacement and replicas. Multiple
replicas need a suitable shared-state design; reusing this single node-local
volume does not by itself provide one.

## Summary

- A PVC requests storage; a PV represents the storage bound to that claim.
- A StorageClass can dynamically provision a PV for a PVC.
- A Pod can be replaced while its PVC and data remain.
- Node-local storage is not replicated storage or a backup.
- Deleting a PVC may delete its backing data, depending on the reclaim policy.

## Homework

- What is the name and reclaim policy of the PV bound to your PVC?
- Which node runs the Pod? What would happen if that node were unavailable?
- Why might the PVC show `Pending` before its first Pod is created?
- How does `ReadWriteOnce` differ from a guarantee that only one Pod can
  mount the volume?

For further reading, see the [Kubernetes persistent volume guide](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
and [k3s storage documentation](https://docs.k3s.io/add-ons/storage).
