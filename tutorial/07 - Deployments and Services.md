# Deployments and Services

So far we have created Pods directly. When we deleted one, we had to create
another ourselves. In this lesson a **Deployment** will maintain two replicas
of our API, and a **Service** will give them a stable address inside the
cluster.

We will also see an important limitation: our API writes its name to a file.
Two running replicas do not automatically share that file, and replacing a
Pod does not necessarily preserve its data.

## What are a Deployment and a Service?

A Deployment describes the desired state of a set of Pods, including their
number and a template for creating them. A Deployment manages a ReplicaSet,
which creates and replaces Pods to work towards the requested replica count.
This is different from the standalone Pods in the previous lessons.

A Service provides a stable network address for a set of matching Pods.
Kubernetes discovers matching Pods through labels and maintains endpoints for
the Service. Our Service will use `ClusterIP`: it is intended for access
inside the cluster, not a public route.

Two replicas can improve availability if one Pod stops, but they do not
guarantee high availability. Kubernetes may place both on the same node;
node failures, insufficient resources, image pulls and application failures
can still affect availability.

## Before we start

You will need:

- The lesson 05 API image available to eligible k3s nodes, either imported on
  them or pullable from a registry configured for the cluster.
- A running k3s cluster, `kubectl` configured for it, and permission to create
  a namespace, Deployment and Service; inspect ReplicaSets, Pods and
  EndpointSlices; and use Pod exec and port-forwarding.
- `curl` on the machine from which you run the port-forwards.
- Enough resources for two Pods. One node is sufficient for the exercise.

These commands assume `kubectl` is configured on your current machine; use
`k3s kubectl` if appropriate for your installation.

```bash
kubectl config current-context
kubectl get nodes
```

Confirm this is the intended cluster. We will not change your current context
or default namespace. Create a separate namespace for the lesson:

```bash
kubectl create namespace hello-replicas-tutorial
```

If it already exists, do not assume it is empty or yours. Choose a different
unused name and substitute it in the commands below. This namespace is
separate from lesson 06: we will not use or change its PVCs.

## Describe the Deployment

Create `hello-deployment.yaml` in a directory of your choice. A copy is
available in [the lesson source directory](../src/07%20-%20Deployments%20and%20Services/hello-deployment.yaml).

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: hello-api
spec:
  replicas: 2
  selector:
    matchLabels:
      app: hello-api
  template:
    metadata:
      labels:
        app: hello-api
    spec:
      containers:
        - name: hello-api
          image: lesson.local/hello-api:0.2.0
          imagePullPolicy: IfNotPresent
          ports:
            - containerPort: 8000
          readinessProbe:
            httpGet:
              path: /
              port: 8000
            periodSeconds: 5
          volumeMounts:
            - name: hello-data
              mountPath: /data
      volumes:
        - name: hello-data
          emptyDir: {}
```

- `replicas: 2` is the desired number of Pods, not necessarily the number
  already running.
- The Deployment selector matches the labels in its Pod template. Use a
  distinct label for this application; selectors determine which Pods a
  controller or Service considers.
- The readiness probe makes an HTTP request to the API. A Pod must be ready
  to be used as a normal Service endpoint. A readiness probe is not a
  liveness probe and does not by itself restart a failing container.
- Each Pod gets its **own** `emptyDir` at `/data`. There is no PVC here: the
  two Pods do not share data, and deleting either Pod removes its volume.

If you use a registry, replace the image with the reference reachable by your
k3s nodes. If an image pull Secret is required, create it in
`hello-replicas-tutorial` using your cluster's approved process and add it
under `template.spec` (alongside `containers`), as in lesson 05. A Secret in
another namespace is not available here. The API has no authentication; do
not expose it publicly.

Create the Deployment and wait for its rollout:

```bash
kubectl apply -n hello-replicas-tutorial -f hello-deployment.yaml
kubectl rollout status -n hello-replicas-tutorial \
  deployment/hello-api --timeout=120s
kubectl get deployment,replicaset,pods -n hello-replicas-tutorial -o wide
```

The Deployment should report two ready replicas. Pod names are generated and
will differ from one run to another. The `NODE` column shows where they run;
they might both be on the same node.

If the rollout times out, inspect the Deployment and Pods:

```bash
kubectl describe deployment hello-api -n hello-replicas-tutorial
kubectl get pods -n hello-replicas-tutorial -o wide
```

Use `kubectl describe pod POD_NAME -n hello-replicas-tutorial` with an actual
Pod name to inspect its events. Check image availability, pull credentials,
resources and readiness failures. Pod logs may help if the container started.

## Give the Pods a Service

Create `hello-service.yaml` in the same directory. A copy is available in
[the lesson source directory](../src/07%20-%20Deployments%20and%20Services/hello-service.yaml).

```yaml
apiVersion: v1
kind: Service
metadata:
  name: hello-api
spec:
  type: ClusterIP
  selector:
    app: hello-api
  ports:
    - port: 80
      targetPort: 8000
      protocol: TCP
```

The selector matches the Pods' `app: hello-api` label. The Service listens on
port `80` and forwards traffic to port `8000` on an eligible Pod. The Service
and Deployment can share the name `hello-api` because they are different
resource types.

```bash
kubectl apply -n hello-replicas-tutorial -f hello-service.yaml
kubectl get service hello-api -n hello-replicas-tutorial
kubectl get endpointslice -n hello-replicas-tutorial \
  -l kubernetes.io/service-name=hello-api -o yaml
```

Look for the endpoint addresses and their readiness conditions. There should
be two ready Pod endpoints after the rollout; updates can take a moment.
EndpointSlices describe the Service's backends; their addresses are not the
same as the Service's ClusterIP.

From inside one of the Pods, request the Service by its namespace-local DNS
name and Service port. This uses Python already present in the image; no
additional debug image is needed:

```bash
kubectl exec -n hello-replicas-tutorial deployment/hello-api -- \
  python -c "from urllib.request import urlopen; print(urlopen('http://hello-api/').read().decode())"
```

The response should be `{"message": "Hello, Unknown!"}` because both
`emptyDir` volumes are initially empty. This request goes through the Service;
it does not tell us which Pod answered. If it fails, check Service selector,
ready endpoints, port mappings and cluster DNS/networking.

For local access you can also run the following in a terminal:

```bash
kubectl port-forward -n hello-replicas-tutorial \
  --address 127.0.0.1 service/hello-api 18080:80
```

After the forwarding message, `curl http://127.0.0.1:18080/` on the same
machine should return the greeting. **This is not a load-balancing test**:
`kubectl port-forward` selects a Pod for the session, rather than forwarding
each request through the Service's ClusterIP. If that Pod terminates, restart
the port-forward. Stop it with `Ctrl+C` before continuing.

## Compare the replicas' data

Get the two Pod names:

```bash
kubectl get pods -n hello-replicas-tutorial -l app=hello-api -o wide
```

Choose the two ready Pods. In the following commands, replace `POD_A` and
`POD_B` with their **different actual names**; keep track of which is which.
Port-forward each Pod directly, in two separate terminals:

```bash
kubectl port-forward -n hello-replicas-tutorial \
  --address 127.0.0.1 pod/POD_A 18081:8000
```

```bash
kubectl port-forward -n hello-replicas-tutorial \
  --address 127.0.0.1 pod/POD_B 18082:8000
```

Wait for both forwarding messages. If either local port is in use, choose a
different one and adjust its `curl` commands. From a third terminal on the
same machine:

```bash
curl http://127.0.0.1:18081/
curl http://127.0.0.1:18082/

curl -X POST \
  -H 'Content-Type: application/json' \
  -d '{"name":"Alex"}' \
  http://127.0.0.1:18081/

curl http://127.0.0.1:18081/
curl http://127.0.0.1:18082/
```

Initially both GETs should return `Hello, Unknown!`. After the POST, Pod A
should return `Hello, Alex!`, while Pod B should still return
`Hello, Unknown!`. They have separate `emptyDir` volumes, even if they run on
the same node.

Requests sent through the Service can reach different ready Pods and therefore
see different greetings. It does not promise a particular request-by-request
distribution, so repeatedly requesting the Service is not a reliable way to
prove that both Pods were used. The direct Pod requests above make the
difference explicit.

## Watch a Pod get replaced

Stop both Pod port-forwards with `Ctrl+C`. Delete the actual Pod A that
received `Alex` (replace `POD_A` with its name):

```bash
kubectl delete pod POD_A -n hello-replicas-tutorial
kubectl rollout status -n hello-replicas-tutorial \
  deployment/hello-api --timeout=120s
kubectl get pods -n hello-replicas-tutorial -l app=hello-api -o wide
```

The ReplicaSet should create a new Pod to restore the desired count. Wait
until there are two ready Pods; `rollout status` can report success before
the replacement is visible, so repeat the `kubectl get pods` command if
necessary. The replacement has a new name and its own empty volume. Re-check
the Service's EndpointSlices as above: they should eventually reflect the
ready Pods.

To confirm the replacement has no saved name, substitute its new name for
`NEW_POD` and forward it directly:

```bash
kubectl port-forward -n hello-replicas-tutorial \
  --address 127.0.0.1 pod/NEW_POD 18081:8000
```

Once forwarding, run this from another terminal on the same machine:

```bash
curl http://127.0.0.1:18081/
```

It should return `{"message": "Hello, Unknown!"}`. The Deployment replaced
the Pod, not its `emptyDir` data. A Service gives clients a stable address
while endpoints change, but does not restore application state or guarantee
uninterrupted requests during a failure.

## What about persistent shared state?

Lesson 06 used a PVC to keep data beyond the life of a Pod. That solves a
different problem from keeping multiple replicas' state consistent. The
k3s `local-path` volume is tied to one node; `ReadWriteOnce` is not a
single-Pod lock. Some NFS volumes can be mounted by multiple nodes, but
shared filesystem access alone does not coordinate concurrent writes or
make this API safe for multiple replicas.

A real multi-replica application needs a design suited to its data: for
example, a database or service that coordinates updates, with appropriate
backups and recovery. Storage availability and application correctness are
separate concerns. In the optional exercise below we will share NFS storage,
without changing the API, so we can see both the benefit and its limits.

## Optional: Share NFS storage between replicas

If you have an existing dynamically provisioned NFS StorageClass that supports
`ReadWriteMany`, you can try two replicas using a shared PVC. `ReadWriteMany`
requests read-write access from multiple nodes. The example uses
`my-storageclass` as a placeholder: substitute your own StorageClass name.
This exercise creates separate resources; it does not change the original
Deployment or the PVCs from lesson 06.

**This is a teaching experiment, not a concurrency-safe application.** Run
the requests below one at a time. The API writes directly to a shared file
without coordinating with other replicas. Even two overlapping requests can
produce lost updates or incomplete reads; this is not a problem only at
thousands or millions of requests. A shared mount does not provide application
transactions or make concurrent requests safe. Readiness probes also read
the file and may overlap a write, even when your manual requests are
sequential.

### Prepare the shared claim

Stop any port-forward from the earlier exercise. Check the StorageClass:

```bash
kubectl get storageclass my-storageclass -o yaml
```

The output identifies the provisioner, binding mode and reclaim policy, but
does not list supported access modes. Check the provisioner's documentation
or ask your administrator whether `ReadWriteMany` is supported. Confirm that
eligible nodes can reach and mount the NFS export and that its permissions
allow the API to write. NFS setup and any required node-side client support
are outside this lesson. See lesson 06 for more on NFS provisioning.

Use the lesson's `hello-replicas-tutorial` namespace if it still exists and
belongs to you. If you have already deleted it, create it again:

```bash
kubectl create namespace hello-replicas-tutorial
```

Do not create it again if it exists. If it is not yours or the shared
resource names below are already in use, choose an unused namespace and
substitute it in all the commands. Any image pull Secret must exist in the
chosen namespace.

Create `hello-shared-pvc.yaml`, substituting your StorageClass name. A copy is
available in [the lesson source directory](../src/07%20-%20Deployments%20and%20Services/hello-shared-pvc.yaml).

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: hello-shared-data
spec:
  storageClassName: my-storageclass
  accessModes:
    - ReadWriteMany
  resources:
    requests:
      storage: 128Mi
```

This is a new claim and does not copy data from previous exercises. The
requested size is not necessarily an enforced quota; check the provisioner's
behaviour and available space. Create and inspect it:

```bash
kubectl create -n hello-replicas-tutorial -f hello-shared-pvc.yaml
kubectl get pvc hello-shared-data -n hello-replicas-tutorial
```

`Pending` may be expected until a Pod is created if the class uses
`WaitForFirstConsumer`. Do not wait for binding before creating the
Deployment.

### Create shared-storage replicas

Create `hello-shared-deployment.yaml`. Both Pods mount the **same**
`hello-shared-data` claim at `/data`. A copy is available in
[the lesson source directory](../src/07%20-%20Deployments%20and%20Services/hello-shared-deployment.yaml).

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: hello-shared-api
spec:
  replicas: 2
  selector:
    matchLabels:
      app: hello-shared-api
  template:
    metadata:
      labels:
        app: hello-shared-api
    spec:
      containers:
        - name: hello-api
          image: lesson.local/hello-api:0.2.0
          imagePullPolicy: IfNotPresent
          ports:
            - containerPort: 8000
          readinessProbe:
            httpGet:
              path: /
              port: 8000
            periodSeconds: 5
          volumeMounts:
            - name: hello-data
              mountPath: /data
      volumes:
        - name: hello-data
          persistentVolumeClaim:
            claimName: hello-shared-data
```

As before, use your cluster-reachable registry image and add an
`imagePullSecrets` entry under `template.spec` if required. The PVC and
Deployment must be in the same namespace. The original `hello-api` Service
does not select these Pods because their label is different.

Create `hello-shared-service.yaml` for the new Pods. A copy is available in
[the lesson source directory](../src/07%20-%20Deployments%20and%20Services/hello-shared-service.yaml).

```yaml
apiVersion: v1
kind: Service
metadata:
  name: hello-shared-api
spec:
  type: ClusterIP
  selector:
    app: hello-shared-api
  ports:
    - port: 80
      targetPort: 8000
      protocol: TCP
```

Create the Deployment and Service and inspect them:

```bash
kubectl create -n hello-replicas-tutorial -f hello-shared-deployment.yaml
kubectl create -n hello-replicas-tutorial -f hello-shared-service.yaml
kubectl rollout status -n hello-replicas-tutorial \
  deployment/hello-shared-api --timeout=120s
kubectl get pvc hello-shared-data -n hello-replicas-tutorial
kubectl get pods -n hello-replicas-tutorial -l app=hello-shared-api -o wide
kubectl get endpointslice -n hello-replicas-tutorial \
  -l kubernetes.io/service-name=hello-shared-api -o yaml
```

The PVC should be `Bound`, and there should be two ready Pods and two ready
Service endpoints. They may run on the same node; the `NODE` column tells you.
If the rollout fails, inspect the PVC and Pod events, for example:

```bash
kubectl describe pvc hello-shared-data -n hello-replicas-tutorial
kubectl describe pod POD_NAME -n hello-replicas-tutorial
```

Replace `POD_NAME` with an actual shared-storage Pod name. Check provisioning,
NFS connectivity and mount permissions, image access and readiness. A ready Pod
does not prove the API can write: if a request returns an error, inspect its
logs and NFS permissions.

### Write through one Pod, read from the other

Choose the two **shared-storage** Pod names from the output above, not the
original `hello-api` Pods. Substitute their different actual names for
`SHARED_POD_A` and `SHARED_POD_B` below. Forward each one directly in a
separate terminal:

```bash
kubectl port-forward -n hello-replicas-tutorial \
  --address 127.0.0.1 pod/SHARED_POD_A 18081:8000
```

```bash
kubectl port-forward -n hello-replicas-tutorial \
  --address 127.0.0.1 pod/SHARED_POD_B 18082:8000
```

Wait for both forwarding messages. If a local port is in use, choose another
and adjust the commands. In a third terminal on the same machine, run these
requests **one at a time**, waiting for each response:

```bash
curl http://127.0.0.1:18081/
curl http://127.0.0.1:18082/
curl -X POST \
  -H 'Content-Type: application/json' \
  -d '{"name":"Alex"}' \
  http://127.0.0.1:18081/
curl http://127.0.0.1:18082/
```

On a new, empty volume both initial GETs should return
`{"message": "Hello, Unknown!"}`. After Pod A's successful POST, Pod B should
return `{"message": "Hello, Alex!"}`, but it may not see the change
immediately. For example, NFS client caching can affect when a newly created
or updated file becomes visible to another node. The exact behaviour depends
on the clients, server and mount configuration; a delay does not by itself
identify the cause or guarantee when the update will appear.

If Pod B still returns the old greeting, wait a little and repeat its GET:

```bash
curl http://127.0.0.1:18082/
```

If it continues to return the old value or errors, check that the POST
succeeded, that the port-forwards target the intended Pods, and that both
Pods mount the same PVC. Inspect the Pod events, logs and NFS configuration
with your storage administrator rather than assuming it will eventually
update. Unlike the earlier `emptyDir` test, both Pods should be reading the
same file.

This delay illustrates another limitation alongside concurrent writes: shared
NFS files do not automatically provide immediate, coordinated application
state. For applications that require reliable concurrent updates or
read-after-write guarantees, a properly configured database is generally a
better fit. Its consistency, availability and backup behaviour still depend
on its design and configuration.

You can also request the shared Service from inside the cluster:

```bash
kubectl exec -n hello-replicas-tutorial deployment/hello-shared-api -- \
  python -c "from urllib.request import urlopen; print(urlopen('http://hello-shared-api/').read().decode())"
```

Once both Pods see the update, it should return the same greeting. This checks
the Service path but does not identify which Pod answered; the direct requests
establish that both can access the saved name.

### Replace a shared-storage Pod

Stop both port-forwards, then replace only Pod A, using its actual name:

```bash
kubectl delete pod SHARED_POD_A -n hello-replicas-tutorial
kubectl get pods -n hello-replicas-tutorial -l app=hello-shared-api -o wide
```

Wait until two shared-storage Pods are ready, repeating the `get pods`
command as needed. The replacement has a new name. Forward **that replacement**
by substituting its name for `SHARED_NEW_POD`:

```bash
kubectl port-forward -n hello-replicas-tutorial \
  --address 127.0.0.1 pod/SHARED_NEW_POD 18081:8000
```

Once it is forwarding, run this from another terminal on the same machine:

```bash
curl http://127.0.0.1:18081/
```

The response should be `{"message": "Hello, Alex!"}`, though visibility may
again be delayed. The new Pod mounted the same PVC; the name was not stored
in the deleted Pod's `emptyDir`. Stop the port-forward when done.

This demonstrates sharing and Pod replacement, **not node-failure
resilience**: the Pods or replacement may have run on the same node. A
replacement can use the NFS volume on another eligible node only if that
node can mount it. If the NFS server or network fails, both replicas can lose
access. NFS is not automatically replicated or a backup; use suitable
backups and tested restores.

### Clean up the shared exercise

To remove its Service and Deployment while keeping the PVC and data:

```bash
kubectl delete -n hello-replicas-tutorial -f hello-shared-service.yaml
kubectl delete -n hello-replicas-tutorial -f hello-shared-deployment.yaml
```

Keep the PVC and namespace to retain the claim. Before deleting it, inspect
the bound PV and its reclaim policy:

```bash
kubectl describe pvc hello-shared-data -n hello-replicas-tutorial
kubectl describe pv PV_NAME
```

Replace `PV_NAME` with the claim's volume name. Deleting a PVC may permanently
delete its backing data; the PV's reclaim policy and provisioner's
configuration determine what happens. Only if you no longer need the data and
understand that behaviour:

```bash
kubectl delete -n hello-replicas-tutorial -f hello-shared-pvc.yaml
```

With `Retain`, the PV and data require separate administrative handling;
recreating a PVC does not automatically reconnect it. Do not delete the
namespace while it contains a claim or other resources you want to keep.

## Cleaning up

If you created the original `emptyDir` Service and Deployment and have not
already removed them, stop any remaining port-forward with `Ctrl+C`, then
remove them:

```bash
kubectl delete -n hello-replicas-tutorial -f hello-service.yaml
kubectl delete -n hello-replicas-tutorial -f hello-deployment.yaml
```

Deleting that Deployment also removes its managed Pods and their `emptyDir`
data. If you created the namespace solely for this lesson and do not need
anything in it, including the optional shared PVC, you can remove it:

```bash
kubectl delete namespace hello-replicas-tutorial
```

Namespace deletion also deletes its namespaced resources, including any
Secrets or PVCs you may have added. Do not delete it if it contains anything
you want to keep. Resources in the separate lesson 06 namespace are unaffected.

## Looking ahead

In [lesson 08](./08%20-%20Ingress.md), we introduce an Ingress and the k3s
Traefik controller to route HTTP traffic to a Service, including hostnames,
TLS and limiting access to this unauthenticated API.

## Summary

- A Deployment maintains a desired number of Pods through a ReplicaSet.
- A Service selects ready Pods and provides a stable in-cluster address.
- Pod replacement does not automatically preserve `emptyDir` data.
- An NFS `ReadWriteMany` claim can share data between Pods, but shared access
  alone does not make concurrent writes safe or provide backups.

## Homework

- Which labels connect the Service to the Deployment's Pods?
- What happens to the Service endpoints when a Pod is replaced?
- Why is a Service port-forward not a test of Service load distribution?
- What would happen to the saved name if Pod A were replaced?
