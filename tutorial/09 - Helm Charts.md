# Helm Charts

In lesson 08, we deployed an API, Service and Ingress from individual YAML
files. Now we will package those resources as a **Helm chart**. We can then
install the application as a named release and provide values for settings
such as the image, replica count and Ingress hostname.

We will use the existing Traefik controller from lesson 08; this chart does
not install or configure Traefik. Its Ingress is disabled by default and is
enabled later only after checking the route's exposure.

## What is Helm?

- A **chart** contains metadata, default values and templates for Kubernetes
  resources.
- A **release** is an installed instance of a chart, with a name, namespace,
  configuration and revision history.
- **Values** provide inputs to the templates. Chart defaults can be
  overridden by an additional values file or command-line options.

Helm renders templates into Kubernetes manifests and manages the resulting
release. It does not replace Kubernetes: the Deployment, Service, Ingress and
Pods still work as in the previous lessons.

## Before we start

You will need:

- The lesson 05 API image available to eligible k3s nodes, either imported on
  them or pullable from a registry configured for the cluster.
- `helm` and `kubectl` configured to use the intended cluster, with permission
  to create a namespace and manage Deployments, Services, Ingresses and Helm
  release Secrets there.
- A working Traefik controller and IngressClass, plus an approved private
  network path to it, for the later Ingress exercise.
- `curl` on the test machine.

Check the tools and the cluster:

```bash
helm version
kubectl config current-context
kubectl get nodes
```

Confirm the context is the intended cluster. Helm and `kubectl` use your
Kubernetes configuration; ensure neither command is using an override that
points elsewhere. We will not change your current context or default namespace.

**The API is unauthenticated.** Do not enable its Ingress if Traefik is
publicly reachable. Before enabling it, repeat lesson 08's checks for trusted
network or VPN access, the correct controller and an unused hostname. The
chart's Ingress is HTTP-only; a hostname is not access control, and TLS alone
would not add authentication. If you cannot verify access restrictions, leave
Ingress disabled and use port-forwarding instead.

The chart uses a separate `emptyDir` for each Pod, just like the first
Deployment in lesson 07. It does **not** use or change the NFS PVC from that
lesson. Names stored through the API are not shared across replicas and are
lost when their Pods are deleted. This exercise only reads the fresh Pods.

## Explore the chart

From the repository root, enter the lesson directory:

```bash
cd 'src/09 - Helm Charts'
```

The [chart](../src/09%20-%20Helm%20Charts/hello-api) contains:

```text
hello-api/
  Chart.yaml
  values.yaml
  templates/
    deployment.yaml
    service.yaml
    ingress.yaml
```

`Chart.yaml` identifies the chart. Its `version` is the chart's version;
`appVersion` describes the application version and is not the chart version
or an automatic image selection.

The chart's `values.yaml` supplies these defaults:

```yaml
replicaCount: 2

image:
  repository: lesson.local/hello-api
  tag: "0.2.0"
  pullPolicy: IfNotPresent

imagePullSecrets: []

ingress:
  enabled: false
  className: traefik
  host: hello.example.test
```

The Deployment template reads values such as `.Values.replicaCount` and
`.Values.image.repository`. The templates also use `.Release.Name` to name
the resources and label the Pods. The Service selects Pods with the matching
release label, so two releases do not accidentally select each other's Pods.
For this lesson use the release name `hello-demo`; the generated Deployment,
Service and optional Ingress are each named `hello-demo-hello-api`.

The Ingress template is conditional: `ingress.enabled: false` renders no
Ingress. If enabled, it routes the configured host to the chart's Service on
port `80`. The Service forwards to the API's port `8000`.

## Choose values and preview

Create `my-values.yaml` in the current lesson directory:

```yaml
replicaCount: 2

image:
  repository: lesson.local/hello-api
  tag: "0.2.0"
  pullPolicy: IfNotPresent

imagePullSecrets: []

ingress:
  enabled: false
  className: traefik
  host: hello.example.test
```

If that file already exists, choose another name and substitute it in the
commands below rather than overwriting it. The repository ignores the default
`my-values.yaml` path; a differently named values file is not automatically
ignored. Edit the image repository and tag
if you use a registry; for example, the repository could be
`my-cr.local:5000/hwprod` with tag `"0.2.0"`. Use the registry name reachable
by the k3s nodes, not necessarily the development machine. Registry setup is
outside this lesson.

If your cluster requires an image pull Secret, create it in the release
namespace after creating that namespace below, using your cluster's approved
process. Put only its **name** in the values file, for example:

```yaml
imagePullSecrets:
  - name: regcred
```

The Secret must exist in the same namespace as the release's Pods. Do not put
registry passwords, private keys or other credentials in the chart or values
file. Helm stores release information in the cluster; values and rendered
output should not be treated as a safe place for secrets.

Check the chart and preview its rendered resources locally:

```bash
helm lint ./hello-api -f my-values.yaml
helm template hello-demo ./hello-api \
  --namespace hello-helm-tutorial \
  -f my-values.yaml
```

There should be a Deployment with two replicas and a ClusterIP Service, but
no Ingress while `ingress.enabled` is `false`. `helm template` renders YAML;
it does not install resources or prove that images, network access or
permissions will work in the cluster. Review output before installing.

## Install a release

Create a namespace for this lesson:

```bash
kubectl create namespace hello-helm-tutorial
```

If it already exists, do not assume it is empty or yours. Choose a different
unused name and substitute it in **all** the commands below. If you need an
image pull Secret, create it in this namespace now.

Install the chart as `hello-demo`:

```bash
helm install hello-demo ./hello-api \
  --namespace hello-helm-tutorial \
  -f my-values.yaml
helm status hello-demo -n hello-helm-tutorial
kubectl rollout status -n hello-helm-tutorial \
  deployment/hello-demo-hello-api --timeout=120s
kubectl get deployment,service,pods -n hello-helm-tutorial -o wide
```

After the rollout, two Pods should be ready. If they are not, inspect the
Deployment and Pod events as in lesson 07. Image access and Secret problems
are still Kubernetes problems, even when Helm created the Deployment.

See what Helm recorded:

```bash
helm list -n hello-helm-tutorial
helm get values hello-demo -n hello-helm-tutorial
helm get manifest hello-demo -n hello-helm-tutorial
```

`helm get values` shows user-supplied values by default; `helm get manifest`
shows the rendered manifests for the release. Treat the output as potentially
sensitive if you use other charts that render Secrets.

To check the API before exposing any route, forward the Service in a terminal:

```bash
kubectl port-forward -n hello-helm-tutorial \
  --address 127.0.0.1 service/hello-demo-hello-api 18080:80
```

After the forwarding message, run this from another terminal on the same
machine:

```bash
curl http://127.0.0.1:18080/
```

The response should be `{"message": "Hello, Unknown!"}`. This port-forward
selects a Pod; it does not test the normal Ingress path. Stop it with `Ctrl+C`.

## Upgrade the release

Change `replicaCount` in `my-values.yaml` from `2` to `1`, then preview and
upgrade:

```bash
helm template hello-demo ./hello-api \
  --namespace hello-helm-tutorial \
  -f my-values.yaml
helm upgrade hello-demo ./hello-api \
  --namespace hello-helm-tutorial \
  --reset-values \
  -f my-values.yaml
kubectl rollout status -n hello-helm-tutorial \
  deployment/hello-demo-hello-api --timeout=120s
kubectl get deployment,pods -n hello-helm-tutorial -o wide
helm history hello-demo -n hello-helm-tutorial
```

The desired replica count should now be one, and Helm should show another
revision. `--reset-values` starts with chart defaults and applies the supplied
file, rather than relying on values from an earlier release revision. Keep
your intended image and other overrides in that file for later upgrades.
Reducing replicas deletes a Pod and its `emptyDir` data.

If an upgrade fails, inspect `helm status`, the resource events and the
release history. An unsuccessful upgrade is not proof that the cluster was
left unchanged; review its state before retrying.

## Enable and test the Ingress

Before proceeding, repeat the safety checks from lesson 08: the API is
unauthenticated, and this chart does not implement TLS or authentication.
Only enable the route on a controller whose access is restricted to trusted
clients. Confirm the IngressClass, a private controller IP reachable on HTTP
port `80`, and an approved unused hostname. Check existing Ingress and other
controller routes for conflicts. If you cannot verify those requirements,
leave the Ingress disabled and skip this section.

In `my-values.yaml`, set `ingress.enabled` to `true`, and set `className` and
`host` to the approved values for your cluster. The hostname below is only a
placeholder:

```yaml
ingress:
  enabled: true
  className: traefik
  host: hello.example.test
```

Keep the other settings, including your image and replica count, in the file.
Preview the resources, confirm that the Ingress host, class and backend are
correct, then upgrade:

```bash
helm template hello-demo ./hello-api \
  --namespace hello-helm-tutorial \
  -f my-values.yaml
helm upgrade hello-demo ./hello-api \
  --namespace hello-helm-tutorial \
  --reset-values \
  -f my-values.yaml
kubectl get ingress -n hello-helm-tutorial
kubectl describe ingress hello-demo-hello-api -n hello-helm-tutorial
```

The `ADDRESS` field alone does not prove a route is reachable or private.
From the approved test machine, replace `INGRESS_IP` with the private IPv4
address of the controller and use the exact hostname from your values:

```bash
curl --noproxy '*' \
  --resolve hello.example.test:80:INGRESS_IP \
  http://hello.example.test/
```

The expected response is `{"message": "Hello, Unknown!"}`. This tests the
Ingress path through Traefik to the Helm-managed Service. `--resolve` changes
only this request, not DNS. If your environment uses a different port or
HTTPS-only policy, use your administrator's approved test method rather than
bypassing security settings. For errors, use the troubleshooting checks in
lesson 08.

To stop routing without uninstalling the release, set `ingress.enabled` back
to `false` in the values file and run the same `helm upgrade` command. Check
that the Ingress has been removed. Keep your other intended overrides in the
file.

## Clean up

Uninstall the release:

```bash
helm uninstall hello-demo -n hello-helm-tutorial
```

This removes the resources managed by the release, including its Ingress if
enabled and the Pods' `emptyDir` data. It does not remove a separately created
image pull Secret or the namespace. It also does not remove Traefik, registry
images or PVCs from previous lessons.

If you created the namespace solely for this lesson and no longer need
anything in it, remove it too:

```bash
kubectl delete namespace hello-helm-tutorial
```

Deleting a namespace also deletes its namespaced resources, including Secrets
and any PVCs you may have added. Do not delete it if it contains anything you
want to keep.

## Summary

- A chart contains templates and default values; a release is an installed
  instance with its own name and revision history.
- `helm template` previews rendered resources; `helm install` creates a
  release and `helm upgrade` updates it.
- The values file selects the image, replica count and optional Ingress.
- Packaging an application does not provide authentication, shared state,
  TLS or backups.

In [lesson 10](./10%20-%20Publishing%20Helm%20Charts.md), we publish and
retrieve a versioned chart using an OCI registry.

## Homework

- What is the difference between the chart version and `appVersion`?
- Which label keeps two releases' Pods separate?
- What changes in the rendered output when `ingress.enabled` is `false`?
- What happens to `emptyDir` data when a replica is removed?

See the [Helm documentation](https://helm.sh/docs/) for further reading.
