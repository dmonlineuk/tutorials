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
separate concerns. We will not add shared storage or modify the API in this
lesson.

## Cleaning up

Stop any remaining port-forward with `Ctrl+C`, then remove the Service and
Deployment:

```bash
kubectl delete -n hello-replicas-tutorial -f hello-service.yaml
kubectl delete -n hello-replicas-tutorial -f hello-deployment.yaml
```

Deleting the Deployment also removes its managed Pods and their `emptyDir`
data. If you created the namespace solely for this lesson and do not need
anything in it, you can remove it:

```bash
kubectl delete namespace hello-replicas-tutorial
```

Namespace deletion also deletes its namespaced resources, including any
Secrets or PVCs you may have added. Do not delete it if it contains anything
you want to keep. Resources in the separate lesson 06 namespace are unaffected.

## Looking ahead

Next we can introduce an Ingress and the k3s Traefik controller to route HTTP
traffic to a Service. That will involve hostnames, TLS and limiting access to
this unauthenticated API.

## Summary

- A Deployment maintains a desired number of Pods through a ReplicaSet.
- A Service selects ready Pods and provides a stable in-cluster address.
- Pod replacement does not automatically preserve `emptyDir` data.
- Multiple replicas need an appropriate shared-state design.

## Homework

- Which labels connect the Service to the Deployment's Pods?
- What happens to the Service endpoints when a Pod is replaced?
- Why is a Service port-forward not a test of Service load distribution?
- What would happen to the saved name if Pod A were replaced?
