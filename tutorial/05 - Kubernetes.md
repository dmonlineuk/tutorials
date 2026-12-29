# Kubernetes

In the previous lesson, we built an image containing an API and ran it with
Podman. Now let's run the same application in Kubernetes, using a YAML file to
describe what we want to run.

We will use k3s for the examples. The Pod, YAML and `kubectl` concepts also
apply to other Kubernetes distributions and managed services, although the way
we make an image available to the cluster may differ.

## What is Kubernetes?

Kubernetes manages containerised applications across a **cluster** of
machines called **nodes**. Some nodes run control-plane components that manage
the cluster; nodes also provide the resources on which applications can run.

A **Pod** is the smallest deployable unit in Kubernetes. A Pod contains one or
more containers that share networking and can share storage. We will run one
container in our Pod.

With Podman, we started a container directly with `podman run`. With Kubernetes,
we can write a description of a Pod in a YAML file and ask Kubernetes to create
it. Kubernetes then schedules the Pod on an available node and starts its
container there.

## Before we start

You will need:

- A running cluster that you have permission to use.
- `kubectl` configured to communicate with that cluster, and permission to
  create a namespace and a Pod.
- The `hwprod:0.2.0` image built in lesson 04.
- `curl` on the machine from which you will test the API.

The commands below assume `kubectl` is configured on your current machine.
Some k3s installations instead use `k3s kubectl` on a server node; its access
and permissions depend on the installation. If you use that command, adapt the
examples accordingly.

First, check where `kubectl` is pointing and see the nodes:

```bash
kubectl config current-context
kubectl get nodes
```

Make sure the context is the cluster you intend to use before continuing. If
you cannot connect or lack permission, resolve that before creating anything.
We will not change the current context as part of this lesson.

## Make the image available

The image we built with Podman is stored locally. It is not automatically
available to k3s: Kubernetes needs the image on whichever node runs the Pod.
One common solution is a registry that all eligible nodes can access. If the
registry requires authentication, the cluster also needs the appropriate image
pull credentials.

For this first exercise, if you have administrative access to your k3s nodes
and no registry set up, you can import the image into each eligible node's
containerd image store. This is a k3s-specific preparation step; a managed
service such as AKS would normally use a cluster-accessible registry instead.

On the machine where you built the image, tag it and save it as an archive:

```bash
podman tag \
  hwprod:0.2.0 \
  lesson.local/hello-api:0.2.0

podman save \
  -o hello-api-0.2.0.tar \
  lesson.local/hello-api:0.2.0
```

`lesson.local` is only a name for this locally imported image; it is not a
registry we are asking you to connect to. Copy the archive to **each node that
may run the Pod**, for example using `scp` with the node's address and a user
authorised to access it:

```bash
scp hello-api-0.2.0.tar USER@NODE:/tmp/hello-api-0.2.0.tar
```

Replace `USER` and `NODE` with the appropriate values and repeat for each
eligible node. On each of those nodes, import the archive into the Kubernetes
containerd namespace:

```bash
sudo k3s ctr --namespace k8s.io images import /tmp/hello-api-0.2.0.tar
```

The image must be compatible with the node's processor architecture. If you
cannot access the nodes or distribute the image this way, use a registry
accessible to the cluster instead, or ask your cluster administrator for help.
When using a registry, replace the image name in the YAML below with the
registry's full image reference. Do not push an image to a registry unless you
are authorised to use it.

## Create a namespace

A namespace groups namespaced Kubernetes resources. Let's create one for the
tutorial so we can identify our resources easily:

```bash
kubectl create namespace hello-tutorial
```

If the namespace already exists, do not assume it is empty or owned by this
tutorial. Choose a different unused name and substitute it in the commands
below. We will specify the namespace on each command rather than changing the
default namespace for your context.

## Describe a Pod with YAML

Create a file named `hello-pod.yaml` in a directory of your choice:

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
      emptyDir: {}
```

What does this describe?

- `apiVersion` and `kind` identify the Kubernetes resource type: a Pod.
- `metadata.name` gives the Pod its name.
- `spec` describes what should run. Our Pod has one container using the API
  image. `IfNotPresent` uses an image already on the node if available; otherwise
  Kubernetes attempts to pull it.
- `containerPort: 8000` records the port our API listens on. Like `EXPOSE` in
  lesson 04, this does not publish the port.
- `emptyDir` gives the Pod a temporary directory, mounted as `/data` in the
  container. It starts empty, so the first greeting will use `Unknown`.

The application still listens on `0.0.0.0:8000` inside its container, as it
did in lesson 04. It has no authentication, so do not expose it publicly.

## Start and inspect the Pod

Ask Kubernetes to create the Pod described by the file:

```bash
kubectl apply -n hello-tutorial -f hello-pod.yaml
kubectl get pods -n hello-tutorial -o wide
```

The `NODE` column shows where the Pod was scheduled. It may take a little time
to start. Wait for Kubernetes to report the Pod as ready:

```bash
kubectl wait -n hello-tutorial \
  --for=condition=Ready \
  pod/hello-api \
  --timeout=120s
```

If it does not become ready, inspect its details and events:

```bash
kubectl describe pod hello-api -n hello-tutorial
kubectl logs hello-api -n hello-tutorial
```

For example, `ImagePullBackOff` may mean that the image is not available on the
chosen node and cannot be pulled. Check the image name, the node where the Pod
was scheduled and, if using a registry, the registry access and credentials.
Logs may not be available until the container has started.

## Connect to the API

We have not created a Service or Ingress yet. Instead, we can use `kubectl
port-forward` to connect a port on our local machine to the Pod's port `8000`.
Run this in a terminal and leave it open:

```bash
kubectl port-forward -n hello-tutorial \
  --address 127.0.0.1 \
  pod/hello-api 18080:8000
```

Wait for the `Forwarding from 127.0.0.1:18080` message. If the local port is
already in use, choose a different local port and use it in the `curl` commands
below. This connection lasts only while the command is running; it is not a
permanent public route to the application.

In a second terminal on the **same machine** as the port-forward command, send
a GET request:

```bash
curl http://127.0.0.1:18080/
```

The empty volume has no `name.txt`, so the response should be:

```json
{"message": "Hello, Unknown!"}
```

Send a POST request and then read the greeting again:

```bash
curl -X POST \
  -H 'Content-Type: application/json' \
  -d '{"name":"Alex"}' \
  http://127.0.0.1:18080/

curl http://127.0.0.1:18080/
```

Both responses should contain `{"message": "Hello, Alex!"}`. As before, the
application writes the name to `/data/name.txt`; this time `/data` is backed
by the Pod's `emptyDir` volume.

## Replace the Pod

Will the name remain if we replace the Pod? Stop the port-forward with
`Ctrl+C` in its terminal. Then delete the Pod and create it again from the same
file:

```bash
kubectl delete pod hello-api -n hello-tutorial
kubectl apply -n hello-tutorial -f hello-pod.yaml
kubectl wait -n hello-tutorial \
  --for=condition=Ready \
  pod/hello-api \
  --timeout=120s
```

Start the port-forward again in its terminal:

```bash
kubectl port-forward -n hello-tutorial \
  --address 127.0.0.1 \
  pod/hello-api 18080:8000
```

Once it is forwarding, run this from the second terminal:

```bash
curl http://127.0.0.1:18080/
```

The response should once again be `{"message": "Hello, Unknown!"}`. An
`emptyDir` survives a container restart within the same Pod, but its data is
deleted when that Pod is removed from its node. Creating another Pod with the
same name does not restore the old directory.

This is different from the named Podman volume we used in lesson 04. In the
next lesson we will look at Kubernetes persistent storage and how a Pod can
request it.

## Cleaning up

Stop the port-forward with `Ctrl+C`, then remove the tutorial Pod:

```bash
kubectl delete -n hello-tutorial -f hello-pod.yaml
```

If you created the namespace solely for this lesson and no longer need
anything in it, you can remove it too:

```bash
kubectl delete namespace hello-tutorial
```

Deleting a namespace also deletes its namespaced resources. Do not run that
command if the namespace contains anything you want to keep. The image
archives and imported images are not removed by these commands.

## Looking ahead

- **Storage:** Introduce PersistentVolumes, PersistentVolumeClaims and
  StorageClasses using the k3s default where available. Discuss its node-local
  limitations and alternatives without requiring additional storage setup.
- **Resilience:** Use a Deployment and Service with two replicas. Explore Pod
  replacement and why replicas need a suitable shared-state design.
- **Ingress:** Before using Helm, introduce an Ingress resource and the Traefik
  Ingress controller. Route HTTP requests through Traefik to the API's Service,
  and compare this with port-forwarding. Check the existing controller and its
  IngressClass first, and discuss hostnames, TLS and limiting access to the
  unauthenticated teaching API.
- **Helm:** Package the working manifests into a chart with configurable values.
  Include the Ingress and its hostname as chart settings, then verify the route
  through Traefik again after installing the chart.

## Conclusion

We have described and run our API as a Kubernetes Pod. The same image still
runs our application, but Kubernetes decides where to start it. The temporary
storage exercise also showed why an application that needs to keep data beyond
the life of a Pod needs a different storage arrangement.

## Summary

- A cluster contains nodes, and a Pod runs one or more containers.
- A YAML manifest describes the resource we want Kubernetes to create.
- The image must be available to the node running the Pod.
- `kubectl` can apply manifests, inspect resources and forward a local port.
- An `emptyDir` provides temporary storage for a Pod, not persistent storage.

## Homework

- Which node did your Pod run on? What command shows you?
- Change the local side of the port-forward. Does the API's container port need
  to change?
- Use `kubectl logs` after sending requests. What do the log entries show?
- Investigate the difference between restarting a container within a Pod and
  deleting the Pod. What happens to `emptyDir` data in each case?
- What happens if the image name in the manifest is incorrect? How can
  `kubectl describe` help you diagnose it?
