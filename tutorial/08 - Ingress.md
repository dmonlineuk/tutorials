# Ingress

In lesson 07, a Service gave our Pods a stable address inside the cluster.
We also used `kubectl port-forward` to reach a Pod from our own machine. Now
we will use an **Ingress** to route an HTTP request through an existing
Traefik controller to that Service.

The route in this exercise is deliberately simple and uses HTTP, not HTTPS.
Our API has no authentication. **Only create the route if access to Traefik is
restricted to a trusted network or VPN. Do not expose this teaching API to
the public internet.** A hostname is not an access control.

## What is an Ingress?

An Ingress is a Kubernetes resource describing HTTP or HTTPS routing rules,
such as which hostname and path should go to a Service. An **Ingress
controller** reads those rules and configures a proxy to handle the traffic.
Creating an Ingress alone does not install a controller.

The request path in this lesson is:

```text
curl -> Traefik -> hello-api Service -> one ready API Pod
```

By contrast, `kubectl port-forward` establishes a connection through the
Kubernetes API to a selected Pod. It does not test the normal Ingress path.
Neither mechanism makes our application's state safe to share between
replicas.

Kubernetes currently recommends the newer Gateway API for future
development. Ingress remains supported, and is useful to learn because it is
widely deployed, including with k3s and Traefik. We will compare the two later
in the lesson; you do not need to replace a working Ingress to continue.

## Before we start

You will need:

- The lesson 05 API image available to eligible k3s nodes, either imported on
  them or pullable from a registry configured for the cluster.
- A running k3s cluster with `kubectl` configured. You need permission to
  create a namespace, Deployment, Service and Ingress; inspect IngressClasses,
  Pods and EndpointSlices; inspect Ingresses across namespaces; and inspect
  the existing Traefik resources.
- A working Traefik Ingress controller, an IngressClass handled by it, and an
  approved private network path from your test machine to its HTTP listener.
- `curl` on the test machine.

The commands assume `kubectl` is configured on your current machine; use
`k3s kubectl` if appropriate for your installation.

First, check the cluster and existing controller:

```bash
kubectl config current-context
kubectl get nodes
kubectl get ingressclass
kubectl get deployment,service -n kube-system -l app.kubernetes.io/name=traefik
```

Confirm the context is the intended cluster. K3s normally installs Traefik, but
it can be disabled or customised. Look for its Deployment and Service; names,
namespace and labels can differ in customised installations. If this command
does not find the controller, ask your administrator how it is installed. We
will not install or modify Traefik in this lesson.

The example below uses an IngressClass named `traefik`. Inspect it:

```bash
kubectl get ingressclass traefik -o yaml
```

Confirm that the class exists and is handled by the Traefik controller you
intend to use. If your approved class has a different name, use that name in
the Ingress YAML. An IngressClass resource alone does not prove that the
controller is healthy or configured to watch your namespace.

### Check access and choose a hostname

Find an **approved private IP address** and port on which your test machine
can reach Traefik. For a standard k3s installation, inspecting its Service
may help:

```bash
kubectl get service traefik -n kube-system -o wide
kubectl describe service traefik -n kube-system
```

The default k3s Traefik Service is commonly a LoadBalancer using ports 80 and
443. Depending on your installation, the address may be a load balancer IP
or an eligible node IP. `EXTERNAL-IP` or an Ingress `ADDRESS` is not
necessarily public, private, reachable from your machine, or safe to expose;
verify your actual network, firewall and controller configuration. Do not
assume every node accepts traffic. Ask your administrator if unsure.

The commands below assume an IPv4 address reachable over **HTTP port 80**.
If your controller uses another port, HTTPS-only routing, or another access
method, follow your administrator's approved instructions instead of changing
cluster-wide settings or bypassing TLS.

We use `hello.example.test` as a placeholder hostname. Choose an unused
hostname for this route and substitute it in the YAML and commands if
necessary. Check existing routes before proceeding:

```bash
kubectl get ingress --all-namespaces
```

Other routing resources or controllers may also claim a hostname. Do not
overwrite or conflict with an existing route; check with your administrator.
You do not need to configure DNS for this exercise: `curl --resolve` will
temporarily direct this one test request to your chosen IP while sending the
hostname in the HTTP request.

**Before creating the Ingress**, verify that the controller's reachable
interfaces and network controls restrict this route to trusted clients.
Adding a DNS entry or omitting one does not secure a route: anyone who can
reach the controller can send the matching Host header. TLS encrypts traffic
but does not by itself authenticate users or make this API safe to expose.
If you cannot verify the exposure or access restrictions, stop here.

## Prepare the application

We will reuse the Deployment and Service from lesson 07 in a **new**
namespace. Their Pods use separate `emptyDir` volumes; this exercise does not
use or change the NFS PVC. We will only send a GET request, so the response
from either fresh Pod should be `Hello, Unknown!`.

From the repository root, create a fresh working directory and copy the
examples:

```bash
mkdir hello-ingress-lesson
```

If the directory already exists, choose another unused directory rather than
overwriting your files. Once the directory is created, run:

```bash
cp 'src/07 - Deployments and Services/hello-deployment.yaml' hello-ingress-lesson/
cp 'src/07 - Deployments and Services/hello-service.yaml' hello-ingress-lesson/
cp 'src/08 - Ingress/hello-ingress.yaml' hello-ingress-lesson/
cd hello-ingress-lesson
```

Substitute your chosen directory in these commands if you used a different
name. If you are not working from the repository root, copy the
[Deployment](../src/07%20-%20Deployments%20and%20Services/hello-deployment.yaml),
[Service](../src/07%20-%20Deployments%20and%20Services/hello-service.yaml)
and [Ingress](../src/08%20-%20Ingress/hello-ingress.yaml) examples into a
directory of your choice instead.

First create the namespace:

```bash
kubectl create namespace hello-ingress-tutorial
```

If the namespace already exists, stop and use a different unused name in
**all** the lesson's commands. Do not assume it is empty or yours.

If using a registry, edit `hello-deployment.yaml` to use the image reference
reachable from the k3s nodes. If an image pull Secret is required, create it
in the new namespace using your cluster's approved process and add it under
`template.spec` in the Deployment, as in lesson 07.

Create the application:

```bash
kubectl create -n hello-ingress-tutorial -f hello-deployment.yaml
kubectl create -n hello-ingress-tutorial -f hello-service.yaml
kubectl rollout status -n hello-ingress-tutorial \
  deployment/hello-api --timeout=120s
kubectl get pods,service -n hello-ingress-tutorial -o wide
kubectl get endpointslice -n hello-ingress-tutorial \
  -l kubernetes.io/service-name=hello-api -o yaml
```

Wait for two ready Pods and check for their ready Service endpoints. If the
rollout fails, inspect the Deployment and Pod events as in lesson 07.

## Describe the Ingress

Open your copy of `hello-ingress.yaml`:

```yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: hello-api
spec:
  ingressClassName: traefik
  rules:
    - host: hello.example.test
      http:
        paths:
          - path: /
            pathType: Prefix
            backend:
              service:
                name: hello-api
                port:
                  number: 80
```

- `ingressClassName` selects the controller's class.
- `host` matches the hostname in the HTTP request; replace the placeholder
  with your approved hostname if needed.
- `path: /` with `Prefix` matches `/` and paths below it. The API itself
  only handles `/`, so a matching Ingress path does not guarantee that the
  application accepts every path.
- The backend is the **Service** named `hello-api` on its Service port `80`,
  not the Pod's container port `8000`. The Service must be in the same
  namespace as the Ingress.

After confirming access restrictions and checking for route conflicts, create
and inspect the Ingress:

```bash
kubectl create -n hello-ingress-tutorial -f hello-ingress.yaml
kubectl get ingress hello-api -n hello-ingress-tutorial
kubectl describe ingress hello-api -n hello-ingress-tutorial
```

Look for the class, host, path, backend and events. The `ADDRESS` field can
take time to appear and is not, by itself, proof that the route is reachable
or restricted to a trusted network.

## Test the route

On the machine that can reach the approved Traefik address, replace
`INGRESS_IP` with that **private IPv4 address**. Use the same hostname you
put in the Ingress:

```bash
curl --noproxy '*' \
  --resolve hello.example.test:80:INGRESS_IP \
  http://hello.example.test/
```

`--resolve` supplies an address for this `curl` request without changing DNS
or a hosts file. It still sends `hello.example.test` as the HTTP hostname,
which Traefik uses to match the rule. `--noproxy '*'` keeps this test from
being redirected through an HTTP proxy. The placeholder `INGRESS_IP` must be
replaced with an address, not a hostname.

A successful response should be:

```json
{"message": "Hello, Unknown!"}
```

This request goes through Traefik and the Service to a ready Pod. It does not
prove that every replica handled a request, or that traffic is distributed
equally. No port-forward needs to be running.

If it fails:

- A connection error can indicate the chosen address or port is unreachable,
  blocked, or not serving Traefik on that interface.
- A `404` may mean the hostname, path or IngressClass did not match a route,
  or that the application returned `404`. Inspect the Ingress and confirm the
  exact hostname and path.
- A `502` or `503` can indicate a backend problem. Check the Service port,
  selector, ready Pods and EndpointSlices.
- A redirect to HTTPS or a certificate error may reflect your controller's
  existing policy. Follow your administrator's guidance; do not disable
  security settings to make the example work.

Controller configuration and versions affect the exact response. Use
`kubectl describe ingress`, the Service and Pod events, and controller logs
where permitted to investigate; do not assume one status code has only one
cause.

## Hostnames and TLS

Real clients need a way to resolve the hostname to the appropriate Ingress
address, such as private DNS. The `curl --resolve` test changes only that
single request; it does not create DNS or make the hostname resolvable for
other clients.

HTTP sends traffic without TLS encryption. For HTTPS, the controller needs an
appropriate certificate and private key, and the Ingress and controller must
be configured for TLS for the chosen hostname. Certificates can be supplied
through Kubernetes TLS Secrets or managed by an approved certificate system.
Certificate provisioning, private DNS and controller configuration depend on
your environment and are outside this lesson. Do not commit keys or Secrets
to the repository.

TLS does not add application authentication, prevent concurrent-write
problems, or restrict who may reach the application. For an actual service,
also consider authentication, authorisation, network policy and appropriate
firewall or VPN controls.

## A look at Gateway API

Gateway API is a newer set of Kubernetes resources for configuring network
traffic. It separates the traffic-handling infrastructure from the routes
that applications attach to it. This can make shared infrastructure easier
to manage and provides more standardised routing features, including HTTP
header matching and traffic weighting. Feature support can still vary by
controller and version.

The main resources for an HTTP route are:

- **GatewayClass** identifies a class of Gateways and the controller
  responsible for it. It is conceptually similar to choosing an
  IngressClass, although the resources are not interchangeable.
- **Gateway** represents an instance of traffic-handling infrastructure.
  Its listeners specify details such as protocol, port, optional hostname
  and TLS configuration, and which routes are allowed to attach.
- **HTTPRoute** attaches to a Gateway and describes HTTP matching and
  forwarding rules, such as a hostname and path leading to a Service.

In a larger organisation, a platform team might manage the GatewayClass and
Gateway, while an application team manages the HTTPRoute and Service. A home
lab can still use the same structure even if one person manages everything.
For example, the route we just made would conceptually look like this:

```text
curl -> Gateway listener -> HTTPRoute -> hello-api Service -> ready API Pod
```

The controller implements the configuration: the resource names above are
not themselves a proxy. **Traefik can implement Gateway API as well as
Ingress**, so learning Gateway API does not necessarily mean replacing
Traefik. The Ingress route you just tested can remain in place.

For comparison, here is an illustrative HTTPRoute for the same hostname and
Service. This is **not** a complete, ready-to-apply example: it assumes a
compatible Gateway named `example-gateway` already exists in the same
namespace and has a listener that accepts the route.

```yaml
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: hello-api
spec:
  parentRefs:
    - name: example-gateway
  hostnames:
    - hello.example.test
  rules:
    - matches:
        - path:
            type: PathPrefix
            value: /
      backendRefs:
        - name: hello-api
          port: 80
```

`parentRefs` selects the Gateway, and `backendRefs` points to the Service
port, just as our Ingress backend did. The Gateway listener must allow the
route to attach, and its hostname must be compatible with the route's
hostname. Cross-namespace attachments or backend references have additional
permission rules. Creating this HTTPRoute alone would not create the Gateway
or guarantee a working route.

### Can my k3s cluster use it?

Gateway API support depends on your k3s and Traefik versions and
configuration. The Gateway API resource definitions and a compatible
controller are separate requirements. K3s packaging varies by version, and
Traefik's Gateway provider may need enabling separately; a working Traefik
Ingress does **not** prove Gateway API is enabled. Check the
[k3s networking documentation](https://docs.k3s.io/networking/networking-services)
and the documentation for your installed Traefik version before making any
changes.

You can inspect what the API server knows without changing the cluster:

```bash
kubectl api-resources --api-group=gateway.networking.k8s.io
```

If `gatewayclasses`, `gateways` and `httproutes` are listed, their resource
types are available; this does not prove a controller is installed, enabled
or healthy. If you have permission to inspect them, look for existing
resources:

```bash
kubectl get gatewayclass
kubectl get gateway --all-namespaces
kubectl get httproute --all-namespaces
```

If the resource types are absent, do not run the latter commands: they cannot
list resources the API server does not know. A permission error is different
from an empty list; ask your administrator if you cannot inspect them.
Existing resources can be examined with `kubectl describe`, including their
status conditions. For example, route conditions such as `Accepted` and
`ResolvedRefs` help show whether the controller accepted the route and
resolved its references. Their meaning is specific to the parent and
controller reporting them; they are not proof that the route is reachable
or secure.

This is a read-only introduction: we are not installing CRDs, enabling a
provider or creating a Gateway or HTTPRoute. Those changes can affect shared
cluster routing. A practical migration should first check version
compatibility, access restrictions and existing route conflicts. The
[Kubernetes Gateway API overview](https://kubernetes.io/docs/concepts/services-networking/gateway/)
is a useful starting point.

## Cleaning up

Remove the route first so Traefik no longer routes this hostname to the
tutorial Service:

```bash
kubectl delete -n hello-ingress-tutorial -f hello-ingress.yaml
```

Then remove the application resources created for this lesson:

```bash
kubectl delete -n hello-ingress-tutorial -f hello-service.yaml
kubectl delete -n hello-ingress-tutorial -f hello-deployment.yaml
```

If you created the namespace solely for this lesson and do not need anything
in it, remove it too:

```bash
kubectl delete namespace hello-ingress-tutorial
```

Namespace deletion also deletes its namespaced resources, including Secrets
and any PVCs you may have added. Do not delete it if it contains anything you
want to keep. This lesson does not delete or change Traefik, DNS or the
resources in the earlier lesson namespaces.

## Looking ahead

In [lesson 09](./09%20-%20Helm%20Charts.md), we package the Deployment,
Service and Ingress into a Helm chart, making settings such as the image and
hostname configurable.

## Summary

- An Ingress controller routes HTTP requests according to Ingress rules.
- A host and path select a backend Service and its Service port.
- `curl --resolve` tests a hostname against an address without changing DNS.
- Restrict access to this unauthenticated API; TLS alone is not access control.
- Gateway API separates Gateway infrastructure from routes and can also use
  Traefik, when configured and supported.

## Homework

- Which port does the Ingress reference, and which port does the API use?
- Why does `curl --resolve` need both a hostname and an IP address?
- How does a Service port-forward differ from a request through Traefik?
- What other protections would be needed before exposing a real API?

See the [Kubernetes Ingress guide](https://kubernetes.io/docs/concepts/services-networking/ingress/)
and [k3s networking documentation](https://docs.k3s.io/networking/networking-services)
for further reading.
