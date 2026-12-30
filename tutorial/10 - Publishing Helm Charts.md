# Publishing Helm Charts

In lesson 09, we installed a chart from a directory on our own machine. How
could another machine or a deployment pipeline install the same chart without
copying that directory? We can package the chart and publish it to a registry.

This lesson uses an **OCI registry**, which may be the same registry you
already use for container images if it supports Helm chart artifacts. The
registry and its configuration are outside this lesson. We will package the
lesson 09 chart, push it, pull it into a separate directory and install the
downloaded package.

## Charts, images and registries

A chart is a package of Kubernetes templates and defaults. It is not the API
container image: installing the chart still causes the cluster to obtain the
image separately. The chart version and the image tag are separate too.

Helm can distribute charts in two common ways:

- An **OCI registry** stores chart packages as OCI artifacts. Helm refers to
  these using `oci://` addresses. This is the approach we will practise.
- A **traditional Helm repository** serves an `index.yaml` and chart packages
  over HTTP(S). Clients commonly use `helm repo add` and `helm repo update`.
  OCI registries do not use that index or those commands.

A Git repository can hold the chart's editable source and history; the OCI
registry stores the packaged chart for distribution. Publishing the package
does not automatically commit source changes to Git or build and push the
container image.

## Before we start

You will need:

- The [lesson 09 chart](../src/09%20-%20Helm%20Charts/hello-api) and a
  recent Helm version with OCI support. Helm 3.8 or later has OCI support
  enabled by default.
- An existing registry that supports OCI Helm chart artifacts, reachable from
  the machine running Helm, and permission to push and pull a chart in a
  suitable repository path. Some registries require a project or repository
  to be created in advance.
- For the install test: `kubectl` and Helm configured for the intended
  cluster, permission to create a namespace and manage a release, and the
  API image available to eligible k3s nodes as in lesson 09.
- `curl` on the machine used for the port-forward.

We use `my-cr.local:5000` as a **placeholder** for the registry address
reachable from the Helm machine and `helm-charts` as an example repository
path. Substitute your own authorised address and path throughout. They need
not be the same hostname or repository used by the k3s nodes for image pulls.
Do not publish to a registry you are not authorised to use.

```bash
helm version
kubectl config current-context
kubectl get nodes
```

Confirm the context is the intended cluster. These commands do not change
your context or default namespace.

### Registry access and TLS

Helm communicates with the chart registry **from the machine running Helm**.
Its registry login and TLS setup are separate from Podman's login and k3s
node image-pull configuration. A successful Podman push does not guarantee
that Helm can push OCI charts, or that k3s can pull the image referenced by
the chart. If authentication is required, use a registry account with only
the necessary permissions.

These examples assume HTTPS with a certificate trusted by Helm. If your
registry uses a private CA, configure trust using your organisation's
approved process and the documentation for your Helm version. Avoid disabling
certificate verification.

If authentication is required, log in with the registry hostname and port
only, replacing the placeholder username and address. For HTTPS:

```bash
helm registry login my-cr.local:5000 --username REGISTRY_USER
```

For an explicitly approved **HTTP-only** registry, use this command instead:

```bash
helm registry login my-cr.local:5000 --username REGISTRY_USER --plain-http
```

Enter the password or token at Helm's prompt; do not put it in a command,
values file or repository. If the registry permits anonymous push and pull,
login is not needed. Helm stores login information on the Helm machine;
protect that account and its configuration.

For an HTTP-only registry, use the `--plain-http` alternatives for the push
and pull below as well, even if login is not required. HTTP is not encrypted:
credentials and traffic may be exposed. Use it only on an appropriately
trusted network and prefer HTTPS with a trusted certificate. Flag availability
varies by Helm version; check `helm COMMAND --help` for your installed version
and use a supported version if `--plain-http` is unavailable.

## Package the chart

From the repository root, create a fresh working directory and enter it:

```bash
mkdir helm-publishing-lesson
```

If the directory already exists, choose another unused name; do not overwrite
existing files. Then, substituting your chosen directory if different:

```bash
cd helm-publishing-lesson
helm lint '../src/09 - Helm Charts/hello-api'
helm package '../src/09 - Helm Charts/hello-api' --version 0.1.1
```

This creates `hello-api-0.1.1.tgz` in the working directory. `--version`
sets the **packaged chart version** to `0.1.1` without editing the original
`Chart.yaml`; the application version and image tag are unchanged. For a real
release, maintain the intended chart version in source control as part of
your release process.

Inspect the package before sharing it:

```bash
helm show chart ./hello-api-0.1.1.tgz
helm show values ./hello-api-0.1.1.tgz
```

Confirm the chart name is `hello-api` and version is `0.1.1`. The archive
contains the chart's templates and default values, not your separately saved
lesson 09 `my-values.yaml` or the container image. Do not put credentials,
private keys or environment-specific secrets into the chart.

## Push the package

Before pushing, check your registry's UI or approved tooling to confirm that
the destination `helm-charts/hello-api` and tag `0.1.1` are appropriate and
unused. **Do not overwrite a chart version someone may depend on.** Some
registries allow a tag to be replaced; others reject it. A failed pull is not
proof that a tag is absent: authentication or network access may have failed.
If the version is already present or its status is uncertain, choose a new
version and repackage with that version, updating the filename and version in
all the commands below.

For the example address and path, choose **one** push command. For HTTPS:

```bash
helm push ./hello-api-0.1.1.tgz oci://my-cr.local:5000/helm-charts
```

For an HTTP-only registry, use this instead:

```bash
helm push ./hello-api-0.1.1.tgz oci://my-cr.local:5000/helm-charts \
  --plain-http
```

Use the registry path **without** the chart name or tag in this push command.
Helm takes the name and version from the package, so the resulting reference
is `my-cr.local:5000/helm-charts/hello-api:0.1.1`. Helm prints a digest on
success; record it if you want to compare it with the subsequent pull.

If the push fails, check registry reachability, OCI artifact support,
credentials, repository path, permissions and TLS. Registry software may
require a project or repository to exist first. Do not assume a failed push
left no remote artifacts; inspect the registry before retrying.

## Pull and inspect the published chart

Create a separate download directory, then pull the chart by name and exact
version:

```bash
mkdir downloaded
```

If `downloaded` already exists, choose an unused directory and substitute it
below. Choose **one** pull command. For HTTPS:

```bash
helm pull oci://my-cr.local:5000/helm-charts/hello-api \
  --version 0.1.1 \
  --destination downloaded
```

For an HTTP-only registry, use this instead:

```bash
helm pull oci://my-cr.local:5000/helm-charts/hello-api \
  --version 0.1.1 \
  --destination downloaded \
  --plain-http
```

Then inspect the downloaded archive:

```bash
helm show chart ./downloaded/hello-api-0.1.1.tgz
helm show values ./downloaded/hello-api-0.1.1.tgz
```

For a pull, unlike a push, the OCI address **includes** the chart name. The
displayed chart name and version should match the package you pushed. Compare
the OCI digest printed by the pull with the digest from the push; a mismatch
means you did not retrieve the same registry artifact. A matching digest
identifies that artifact, but does not by itself establish who published it
or whether it is trustworthy. Signing and verifying charts are separate
topics.

Pulling the chart proves Helm can retrieve the package; it does not install
anything in the cluster or verify the image is accessible to k3s.

## Install the downloaded package

Create `my-values.yaml` in this working directory with the values needed for
your cluster. Do not copy credentials into it. Keep Ingress disabled for this
test:

```yaml
image:
  repository: lesson.local/hello-api
  tag: "0.2.0"
  pullPolicy: IfNotPresent

imagePullSecrets: []

ingress:
  enabled: false
```

If the file already exists, choose another name and substitute it below.
When using a private image registry, replace the image repository and tag
with the reference reachable by the k3s nodes. If an image pull Secret is
required, create it in the namespace below using your cluster's approved
process, and replace `imagePullSecrets: []` with:

```yaml
imagePullSecrets:
  - name: regcred
```

Use your Secret's name. This is a separate Kubernetes credential from Helm's
chart-registry login. Do not commit this local values file; unlike the
specific lesson 09 path, it is not automatically ignored by this repository.

Preview the **downloaded archive**, not the original chart directory:

```bash
helm template hello-package ./downloaded/hello-api-0.1.1.tgz \
  --namespace hello-published-tutorial \
  -f my-values.yaml
```

There should be a Deployment and Service and no Ingress. The chart defaults
to two replicas with separate `emptyDir` volumes; it does not mount the NFS
PVC from lesson 07. The API remains unauthenticated. This test does not expose
it through Traefik.

Create a fresh namespace:

```bash
kubectl create namespace hello-published-tutorial
```

If the namespace exists, choose an unused name and substitute it in all
commands. If required, create your image pull Secret in the new namespace
before installing.

```bash
helm install hello-package ./downloaded/hello-api-0.1.1.tgz \
  --namespace hello-published-tutorial \
  -f my-values.yaml
kubectl rollout status -n hello-published-tutorial \
  deployment/hello-package-hello-api --timeout=120s
kubectl get deployment,service,pods -n hello-published-tutorial -o wide
```

Two Pods should become ready. If they do not, inspect the Deployment and Pod
events, checking image availability and image pull credentials as in lesson
09. In one terminal, forward the Service:

```bash
kubectl port-forward -n hello-published-tutorial \
  --address 127.0.0.1 service/hello-package-hello-api 18080:80
```

After the forwarding message, run this on the same machine in another
terminal:

```bash
curl http://127.0.0.1:18080/
```

The fresh Pod should return `{"message": "Hello, Unknown!"}`. Stop the
port-forward with `Ctrl+C` when done. This verifies installation from the
downloaded package; it is not a test of Ingress or shared storage.

Helm can also install directly from an OCI reference using `helm install` with
the chart name, `--version` and your values file. In that case the machine
running Helm still needs registry access; the cluster does not download the
chart on Helm's behalf.

## Clean up

Uninstall the release:

```bash
helm uninstall hello-package -n hello-published-tutorial
```

This removes its managed resources and `emptyDir` data, not the chart in the
registry. If the namespace was created solely for this lesson and contains
nothing you need, remove it too:

```bash
kubectl delete namespace hello-published-tutorial
```

Deleting a namespace also deletes its Secrets and any PVCs you may have added.
Do not delete it if it contains anything you want to keep. The package files,
local values file and registry chart remain. Remote chart deletion and any
registry retention policy are managed separately; do not delete shared
artifacts without confirming nobody needs them.

If you logged in only for this exercise and no longer need Helm's stored
credentials for the registry, you can log out:

```bash
helm registry logout my-cr.local:5000
```

This affects Helm's stored login on this machine, not Podman or k3s. Do not
log out if another workflow depends on that Helm login.

## Summary

- `helm package` produces a versioned chart archive.
- `helm push` publishes it to an OCI registry; `helm pull` downloads it by
  chart name and version.
- The chart registry, container image registry and cluster image credentials
  are distinct concerns, even if they use the same server.
- Publishing a chart does not make the application or its storage resilient.

## Homework

- Why is the chart name omitted from the `helm push` destination but included
  in the `helm pull` reference?
- What happens to the published chart when you uninstall a release?
- How do chart version, application version and image tag differ?
- What does a matching OCI digest tell you, and what does it not tell you?

See the [Helm OCI registry guide](https://helm.sh/docs/topics/registries/)
and [traditional chart repository guide](https://helm.sh/docs/topics/chart_repository/)
for further reading.
