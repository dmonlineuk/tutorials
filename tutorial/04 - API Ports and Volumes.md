# API, Ports & Volumes

In the previous lesson, our Python script read a name from a file and printed a
greeting. This time, we will keep the application running as an API. We will
send it a GET request to read the greeting and a POST request to change the name.
The name will still be stored in `/data/name.txt`.

We will learn how to publish a container port, introduce `WORKDIR` and `EXPOSE`,
and compare a bind mount with a named volume. The Python code is only here to
give us something to run; its details are outside the scope of this lesson.

## Plan the next version

Our previous images were named `hwdev:0.1.0` and `hwprod:0.1.0`. For this
lesson, we will build `hwdev:0.2.0` and `hwprod:0.2.0`. The versions are tags
we choose, so building these images does not replace the `0.1.0` tags.

Semantic version numbers take the form `MAJOR.MINOR.PATCH`. Generally, a major
version marks incompatible changes, a minor version adds functionality, and a
patch version fixes bugs. Versions beginning with `0` are for initial development,
when the public interface may change. Here we are choosing `0.2.0` to mark the
addition of our API.

Tags are labels, not guarantees: we could accidentally reassign a version tag.
As we saw in lesson 01, a digest identifies a particular image more precisely.

Let's work in a new directory so we do not overwrite files from lesson 03:

```bash
mkdir hello-api-lesson
cd hello-api-lesson
mkdir shared data
```

If `hello-api-lesson` already exists, choose another new directory name instead.
Our source code will be in `shared`, while `data` will be our first bind mount
for `/data`.

## Create the API

Create `shared/hello_api.py` using an editor, or use this heredoc from the host:

```bash
cat <<'EOF' > shared/hello_api.py
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

NAME_FILE = Path("/data/name.txt")


class GreetingHandler(BaseHTTPRequestHandler):
    def respond(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path != "/":
            self.respond(404, {"error": "Not found"})
            return
        try:
            name = NAME_FILE.read_text(encoding="utf-8").strip()
        except FileNotFoundError:
            name = "Unknown"
        except (OSError, UnicodeError) as error:
            self.log_error("Cannot read name file: %s", error)
            self.respond(500, {"error": "Cannot read name"})
            return
        self.respond(200, {"message": f"Hello, {name}!"})

    def do_POST(self):
        if self.path != "/":
            self.respond(404, {"error": "Not found"})
            return
        if self.headers.get_content_type() != "application/json":
            self.respond(415, {"error": "Content-Type must be application/json"})
            return
        try:
            length = int(self.headers.get("Content-Length", ""))
            if not 0 < length <= 4096:
                raise ValueError("Invalid content length")
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self.respond(400, {"error": "Invalid JSON or content length"})
            return
        name = payload.get("name") if isinstance(payload, dict) else None
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
            self.respond(400, {"error": "Provide a name of 1 to 100 characters"})
            return
        name = name.strip()
        if "\n" in name or "\r" in name:
            self.respond(400, {"error": "Name must be on one line"})
            return
        try:
            name.encode("utf-8")
        except UnicodeEncodeError:
            self.respond(400, {"error": "Name must be valid UTF-8"})
            return
        try:
            NAME_FILE.write_text(name + "\n", encoding="utf-8")
        except OSError as error:
            self.log_error("Cannot write name file: %s", error)
            self.respond(500, {"error": "Cannot write name"})
            return
        self.respond(200, {"message": f"Hello, {name}!"})


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8000), GreetingHandler).serve_forever()
EOF
```

The application uses Python's standard library, so we have no extra Python
packages to install. It listens on port `8000` inside the container. A missing
name file gives us `Hello, Unknown!`; a successful POST writes the name to the
file. Invalid requests receive an error rather than changing the file.

This is a simple teaching server, not a production-ready API. It has no
authentication and is not designed for concurrent production workloads. Keep
it on a trusted machine and do not expose it to the public internet.

## Update our development image

In the new directory, create `Containerfile.dev`:

```text
FROM python:3.15-slim-trixie

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
    procps \
    vim \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
EXPOSE 8000

CMD ["python", "hello_api.py"]
```

`WORKDIR /app` sets the working directory for subsequent instructions and for
the default command. `EXPOSE 8000` documents the port the application listens
on. It does **not** publish the port to the host; we must request that when we
run the container.

We are keeping `procps` and `vim` from our earlier development image. Build the
new version:

```bash
podman build \
  -f Containerfile.dev \
  -t hwdev:0.2.0 \
  .
```

Let's give the bind-mounted data directory an initial value:

```bash
echo World > data/name.txt
```

Now run the API in the background:

```bash
podman run -d --rm \
  --name HWApiDev \
  -p 127.0.0.1:18080:8000 \
  -v "$(pwd)/shared:/app:rw" \
  -v "$(pwd)/data:/data:rw" \
  hwdev:0.2.0
```

There are two bind mounts here. The first makes our host's `shared` directory
available as `/app`, so the default command can find `hello_api.py`. The second
makes the host's `data` directory available as `/data`.

As in lesson 03, systems using SELinux may require suitable mount-label options
for the host directories. Host permissions can also prevent a container from
writing to a bind mount.

The port option has this form:

```text
-p HOST_ADDRESS:HOST_PORT:CONTAINER_PORT
```

Here it maps host port `18080` to container port `8000`, and `127.0.0.1`
limits the host-side listener to the local machine. The application listens on
`0.0.0.0` **inside** the container so traffic forwarded to the container can
reach it. These are different network locations. Omitting the host address can
make the published port accessible beyond your machine.

If host port `18080` is already in use, choose another available host port and
use that port in the following `curl` commands. Check the container and its
published port with:

```bash
podman ps
podman port HWApiDev
```

If the container is not running, inspect `podman logs HWApiDev` while it still
exists. Because we used `--rm`, a container that has exited may already have
been removed; for debugging, rerun it without `--rm` to retain its logs.

## Send GET and POST requests

From the host, request the greeting:

```bash
curl http://127.0.0.1:18080/
```

The application may take a moment to start. If the connection is refused,
check that the container is running and try again.

The response is JSON:

```json
{"message": "Hello, World!"}
```

Now send a JSON body using POST:

```bash
curl -X POST \
  -H 'Content-Type: application/json' \
  -d '{"name":"Sandra"}' \
  http://127.0.0.1:18080/
```

The response should be `{"message": "Hello, Sandra!"}`. Request it again and
check the host file:

```bash
curl http://127.0.0.1:18080/
cat data/name.txt
```

The file now contains `Sandra`. We did not restart the container: each GET
reads the current file. We can also edit it on the host and see the next
request reflect the change:

```bash
echo Monica > data/name.txt
curl http://127.0.0.1:18080/
```

This should return `{"message": "Hello, Monica!"}`. Changes to the Python
source itself are visible through the mount too, but this server does not
automatically reload them; restart the container to run changed code.
For example, `podman exec -it HWApiDev /bin/bash` opens a shell in the running
development container, where you can use `vim /app/hello_api.py`. Exit that
shell before stopping the container.

When finished, stop the development container. Its bind-mounted files remain
on the host:

```bash
podman stop HWApiDev
```

## Build the application image

Let's build a separate image that contains the application rather than mounting
the source code. Create `Containerfile.prod`:

```text
FROM python:3.15-slim-trixie

WORKDIR /app
COPY shared/hello_api.py .
EXPOSE 8000

ENTRYPOINT ["python"]
CMD ["hello_api.py"]
```

`COPY` places a snapshot of the script into `/app` at build time. Unlike the
development bind mount, later edits to `shared/hello_api.py` will not change
this image: rebuild and tag a new image to include those edits. This image has
no editor or `procps`; it is a smaller teaching image, not a claim that the
application is ready for production.

```bash
podman build \
  -f Containerfile.prod \
  -t hwprod:0.2.0 \
  .
```

## Use a named volume

Our bind mount used a host directory we chose and could edit directly. A named
volume is storage managed by Podman, identified by a name instead. Both can
outlive a container, but their contents are separate: creating a named volume
does not copy the files from our `data` bind mount.

How much can we store? By default, a container's writable layer, a named volume
and a bind mount all use storage provided by the system hosting them. They are
usually limited by the free space on their respective backing filesystems, not
necessarily all the free space on the host. A bind mount might be on a
different disk from Podman's container and volume storage. Filesystem quotas,
container or volume limits, and available inodes can also restrict writes.

On a Podman machine, container storage and named volumes may be inside a virtual
machine with its own disk limit, even if the physical host has more free space.
Mounted host directories can have different limits again. Container storage is
shared with other images, containers and volumes, so available space can change
as they use it.

Create a new volume and inspect it:

```bash
podman volume create hwapi-data
podman volume inspect hwapi-data
```

Use a different name if `hwapi-data` is already in use, and substitute it in
the commands below. The example assumes a new, empty volume.

Run the application image with the volume mounted at `/data`:

```bash
podman run -d --rm \
  --name HWApiVolume \
  -p 127.0.0.1:18080:8000 \
  -v hwapi-data:/data:rw \
  hwprod:0.2.0
```

Notice the difference: `hwapi-data` is a volume name, whereas
`$(pwd)/data` was a host path. Both are supplied using `-v`. This container
does not mount `/app`; its application code is already in the image.

Since the new volume has no `name.txt`, the first GET returns
`{"message": "Hello, Unknown!"}`. Let's store a name in it:

```bash
curl http://127.0.0.1:18080/

curl -X POST \
  -H 'Content-Type: application/json' \
  -d '{"name":"Alex"}' \
  http://127.0.0.1:18080/
```

### Inspect the volume's contents

The earlier `podman volume inspect` output includes a `Mountpoint` showing where
Podman stores the volume. On a local Linux installation, you may be able to
list its contents and read the file directly from the host:

```bash
podman volume inspect --format '{{.Mountpoint}}' hwapi-data
ls -l "$(podman volume inspect --format '{{.Mountpoint}}' hwapi-data)"
cat "$(podman volume inspect --format '{{.Mountpoint}}' hwapi-data)/name.txt"
```

The file should contain `Alex`. The exact path and permissions depend on your
Podman setup. With a remote connection or Podman machine, the mountpoint may be
on the remote system or inside a virtual machine rather than on your local
filesystem. Podman manages this storage, so avoid modifying it directly.

You can also read the file through the running container without referring to
the host mountpoint:

```bash
podman exec HWApiVolume cat /data/name.txt
```

Now stop and replace the container, then request the greeting again:

```bash
podman stop HWApiVolume

podman run -d --rm \
  --name HWApiVolume \
  -p 127.0.0.1:18080:8000 \
  -v hwapi-data:/data:rw \
  hwprod:0.2.0

curl http://127.0.0.1:18080/
```

The response should still be `{"message": "Hello, Alex!"}`. The container was
removed, but the named volume was not. `--rm` removes the container, not this
named volume.

Stop the container when you are finished:

```bash
podman stop HWApiVolume
```

If you no longer need the stored name, you can explicitly remove the volume:

```bash
podman volume rm hwapi-data
```

This deletes the volume's data. Do not remove it if you want to use that data
again. The `shared` and `data` host directories are unaffected.

## Looking ahead to Kubernetes

The same ideas will matter when we move to Kubernetes: an application listens
on a container port, traffic needs a route to it, and persistent data needs
storage that can outlive an individual container. Kubernetes uses its own
resources, such as Services and PersistentVolumeClaims, to manage these needs.
A Podman named volume is not automatically a Kubernetes volume; we will cover
those differences in a later lesson.

## Conclusion

We have moved from a script that runs once to an API that stays running and
reads and updates persistent data. `WORKDIR` and `EXPOSE` describe parts of
our image, while the port and mount options on `podman run` determine how we
connect to the running container.

## Summary

- Image tags can identify different stages of our development and production images.
- `WORKDIR` sets a working directory; `EXPOSE` documents an intended container port.
- `-p` publishes a container port to a host address and port.
- A GET reads the current greeting; a POST updates the stored name.
- Bind mounts use a chosen host path; named volumes are managed by Podman.
- Named volumes remain after a container is removed until explicitly deleted.

## Homework

- Publish the API on a different host port. Does the container port need to change?
- Send an empty name or invalid JSON. What response do you receive, and does the
  previous name remain?
- Mount `/data` as read-only. What happens to GET and POST requests?
- Create a second named volume. What greeting does it return, and why is it
  different from the first?
- Inspect the development and application images. Where can you find the working
  directory and exposed port?
- Change the source code, rebuild with a new tag, and compare the old and new
  images. Why does the old image not change?
