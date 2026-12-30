# Images

Do you know what image your project needs? For this series of tutorials, we are 
building an API using python. Therefore, we could pick any linux image we want, 
install our dependencies and we're off to the races! But, what choices are there? 
What dependencies come pre-installed on which image?

The range of base images include the following:

| Base image | Characteristics | Comments |
|---|---|---|
|Ubuntu|Familiar, comprehensive package ecosystem|Often unnecessarily large|
|Debian slim|Minimal Debian environment|Excellent general-purpose choice|
|Alpine|Very small, uses musl libc|Great, but occasional compatibility complications|
|Python slim|Debian-based, Python already installed|Excellent for Python applications|
|Distroless|Minimal runtime, little or no shell|Better for later production deployments|
|Scratch|Empty filesystem|Specialised use, usually statically compiled applications|

Distroless and Scratch are more specialised choices. Distroless images minimise
unnecessary software and often provide no shell, reducing the attack surface of
production deployments. Scratch starts with an empty filesystem and is typically
used for statically compiled applications. Both can be useful for keeping a
deployment tightly controlled, but both can also make debugging more difficult
because familiar tools and shells may be unavailable.

Ubuntu would be a great choice if you want a familiar workspace that behaves the
same as you have come to expect when using Ubuntu Server, or even a minimal Ubuntu
Desktop installation. The trade-off would seem that you end up with a bloated 
image. Debian comes a close second, since Ubuntu is based on Debian, but hasn't
had the Canonical treatment, so could be a good contender.

For us, we are building a python application, and we do not intend to spend much
time in the container itself, therefore the Python slim is probably the best 
candidate. It so happens this is also Debian based.

## Using an image - which runtime?

Choosing a container engine is fairly straightforward. Docker and Podman are container
engines that use OCI-compatible runtimes to create and manage containers. They expose
almost the same set of commands from the terminal, so there is little to differentiate
them from a user's perspective. Here are some main points:

- Docker traditionally uses a daemon, commonly running with root privileges.
- Podman is daemonless and supports rootless containers without requiring a privileged daemon.
- Both support rootless configurations, although their approaches differ.

We're using Podman. Search online for your specific command to install Podman,
it is likely to be something like `sudo apt-get install podman` or
`sudo pacman -S podman`.

Note: You can check online for exact syntax differences, but the majority of
commands using `podman ...` work exactly the same with `docker ...`.

## Get the image

Images are stored remotely for easy access. The location where you fetch your base
image could easily become the same location you push and pull your own projects.
Let's pull and run our python slim image. When fetching an image, the only way to 
determine the right image is using tags. Take a look at this command: 
`podman pull name:tag` - this is going to search known image repositories for a 
collection of published images named `name`, then it uses the tag to narrow it down
to a specific image. How do we use this for our purposes? Run the following 
commands:

```bash
podman pull python:slim
podman inspect python:slim
```

We have pulled then examined an image named python, but specifically one that 
matches the tag `slim`. Can we find out which OS distribution or python version
this is? Let's find out...

## Examine the image

```json
[
     {
          "Id": "xxxx",
          "Digest": "sha256:xxxx",
          "RepoTags": [
               "docker.io/library/python:slim",
               "docker.io/library/python:slim-trixie"
          ],
          "RepoDigests": [
               "docker.io/library/python@sha256:xxxx",
               "docker.io/library/python@sha256:xxxx"
          ],
          "Parent": "",
          "Comment": "debuerreotype 0.18",
          "Created": "2026-12-19T03:01:22.033982853Z",
          "Config": {
               "Env": [
                    "PATH=/usr/local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
                    "LANG=C.UTF-8",
                    "PYTHON_VERSION=3.15.3"
               ]
          }
     }
]
```

The output is much longer than this example, so many properties have been omitted.
The excerpt shows the image tag and environment details we need to identify the
image: Trixie is identified by `slim-trixie`, and Python 3.15.3 is identified by
`PYTHON_VERSION`.

## Pin an image using highly specific tags

Now, since we want to build an app using python, and the slim image is probably 
enough, we can definitely go ahead and use this image. But we must plan for the 
future - what if this project continues to grow and develop over time? By the
very nature of using container images, we would be constantly rebuilding our
images from our base, but we need to ensure nothing changes to our base in the
meantime. To illustrate- what if Debian releases a new version above Trixie? What
happens when Python 3.16 comes out of alpha/beta and replaces 3.15 as the latest 
stable release? There may be breaking changes caused by these incidents. Therefore, 
should we need to pull our `python:slim` base image again, how can we ensure we are
safe to use it? We can add more specific terms into our tag. Try these commands:

```bash
podman pull python:3.15-slim-trixie
podman inspect python:3.15-slim-trixie
```

The first thing you notice as the display showing the download progress runs past
much faster, and doesn't seem to show the downloads happening: 
`skipped: already exists`. The next thing to notice is that in the inspect output
the details appear to be identical - that's no surprise since we have used version
names and numbers that were in the original image. But is this really the same image?

Try `podman image list`:

```text
REPOSITORY                       TAG                 IMAGE ID      CREATED       SIZE
docker.io/library/python         slim-trixie         b712a21e16c4  44 hours ago  128 MB
docker.io/library/python         slim                b712a21e16c4  44 hours ago  128 MB
docker.io/library/python         3.15.3-slim-trixie  b712a21e16c4  44 hours ago  128 MB
docker.io/library/python         3.15-slim-trixie    b712a21e16c4  44 hours ago  128 MB
```

For good measure I also included a third and fourth tag - all four have the same 
`IMAGE ID` thus proving that these are the same image, and various tags can be used 
to address that same image. What does this mean? In the repository held at address 
`docker.io` there are a large number of images, all with the same name `python`, and
ultiple tags to use to differentiate between them, but that also can be amended to 
address newer images. Imagine now that trixie has been replaced, and python 3.16 is
out of alpha/beta. If we do something that triggers docker or podman to pull image
`python:slim` we would end up with a different image. Our python code may fail, and 
our app would stop working. So how do we protect our project from this?

One way is to use the image's digest instead of a tag. This guarantees the image we
pull is always the same, regardless of newer releases becoming available. The
following is a real digest for the Python image repository, and we can use it with
'digest pinning':

```bash
podman pull \
  python@sha256:82b100fe5a2c095d1a0fa420414f8a0aff2703543f886fa20938c1b75aceeb20
```

Does this resolve our potential problem? Almost, but while we would be happy to not 
have to deal with breaking changes, we also want bug fixes and security patches as 
they are added. Therefore, we will use `python:3.15-slim-trixie` to try and ensure 
we have the latest patches when they become available, without moving off python 
3.15 or Debian Trixie.

## Run the image

Inspect the command:

```bash
podman run -d --rm \
  --name TestRun \
  python:3.15-slim-trixie \
  /usr/bin/sh -c 'sleep 300'
```

This command runs our image. `-d` tells the run to be detached from the terminal -
without this the terminal will freeze until the container stops. `--rm` tells podman
to remove the running container after completion. This doesn't delete the image,
but it keeps the list of containers clean. We may not always want this - having a
container with specific settings kept around to start and stop at will can have its
uses. `--name OurApp` can be used to give our container a name. In our case we have
called it `TestRun` but this is merely a label, so even `OurApp` would work without
breaking anything. You'll recognise the `name:tag` convention. Notice that if we
hadn't pulled the image in advance, the run command would trigger a pull for us.

The last bit is us telling the container what to do. Our container has nothing 
inside it to run, no scripts at least, so we instruct it to start a shell with 
`/usr/bin/sh`. We can pass a command to the shell, using `-c` and our command is
`sleep 300`. If you are familiar with shell commands, you will recognise that this
will cause the shell to wait for 5 minutes. Remember the `-d`? If we excluded this, 
our shell would also freeze while it waited for the container to stop, for the full 
5 minutes. Since we want to interact with the container while it is running, we can 
use `-d`.

## Interacting with the container

After running the `podman run ...` command above, we can see the running container
using `podman ps`:

```text
CONTAINER ID  IMAGE                                      COMMAND               CREATED         STATUS         PORTS       NAMES
e4bedc2a1b89  docker.io/library/python:3.15-slim-trixie  /usr/bin/sh -c sl...  22 seconds ago  Up 23 seconds              TestRun
```

So, we know the container is running, and we could keep checking until the line 
disappears after our `podman ps` command to know it is complete. But, what if we 
asked it to do something more complicated than just sleep? How would we be able to 
interact with our container and check what goes on inside?

Look at these commands:

```shell
podman stop TestRun

podman run -it --rm \
  --name TestRun \
  python:3.15-slim-trixie
```

Firstly, we stop the running container. Then we rerun, but we've tweaked the options.
`-d` is removed, we don't want the terminal to detach. `-it` is added - these are two
options that tell podman to immediately attach our terminal to the container
interactively. But, what if we did this without telling the container to do anything? 
Notice We have removed the `/usr/bin/sh -c 'sleep 300'` - what do you think will happen?

After running the commands, you will find yourself dropped into the python interpreter.
This is by design. When we inspected the image, we received a lot of json - one section
that appears in part in the snippet above is the 'config' section:

```json
          "Config": {
               "Env": [
                    "PATH=/usr/local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
                    "LANG=C.UTF-8",
                    "PYTHON_VERSION=3.15.3",
                    "PYTHON_SHA256=xxxx"
               ],
               "Cmd": [
                    "python3"
               ]
          },
```

Note the "Cmd" key, and what it contains - it is the command for the python interpreter.

Let's override this behaviour and try this again:

```shell
podman run -it --rm \
  --name TestRun \
  python:3.15-slim-trixie \
  /usr/bin/sh
```

We're asking the container to run `/usr/bin/sh` instead of `python3`, but without the
sleep command. That way we should be dropped into the shell. Try some shell commands:

```text
# python --version
Python 3.15.3
# cat /etc/os-release
PRETTY_NAME="Debian GNU/Linux 13 (trixie)"
NAME="Debian GNU/Linux"
VERSION_ID="13"
VERSION="13 (trixie)"
VERSION_CODENAME=trixie
DEBIAN_VERSION_FULL=13.8
ID=debian
HOME_URL="https://www.debian.org/"
SUPPORT_URL="https://www.debian.org/support"
BUG_REPORT_URL="https://bugs.debian.org/"
# whoami
root
# pwd
/
# exit
```

The Debian point-release and package patch values are snapshots: they may differ
for a later build of the same `python:3.15-slim-trixie` tag. For this lesson, the
stable values are the Debian major version and Trixie codename. Exact values may
change as Debian releases updates.

We still retain the `--rm` so issuing `podman ps` after exiting the shell should 
reveal the container to be removed.

Note that CMD is not the only way to define what executes upon startup of the 
container. It is worth recognising we can also define a value for ENTRYPOINT. If an 
ENTRYPOINT is defined, this is not overridden by the method shown here. CMD and 
ENTRYPOINT can both be defined - this will be covered in more detail later in this 
series.

Finally, let's think about a real-world situation that may require us to access the
container: debugging. Let's imagine we have a container that has a problem and we
have no idea how to replicate the circumstances that triggers the issue. How might we
do this? Take a look at the original command that sent our container to sleep. We'll
extend the time just in case we are interrupted and can't come back within 5 minutes, 
is maybe 24 hours enough?:

```bash
podman run -d --rm \
  --name TestRun \
  python:3.15-slim-trixie \
  /usr/bin/sh -c 'sleep 86400'
```

So now we have the container running in the background. The `/usr/bin/sh -c 'sleep 86400'`
command gives us a simple shell process that remains active, but it is not our API
application. In this example, we are keeping the container alive so we can practise
interacting with it.

This is different from an application that has genuinely stopped. If the API process
exits, the container may stop too, and `podman exec` cannot run a command in it until
it is started again. If the API process is still running but a GET method is hanging,
the container remains running and we can use `podman exec` to inspect processes,
network configuration, ports, or logs while the problem is occurring.

```bash
podman ps
```

So, as a user who knows nothing about this container, how would I interact with it? We
can run a new version of the image of course, but that might mask exactly what is going
on inside _this_ container. Let's interact with an already running container:

```bash
podman exec -it \
  TestRun \
  /usr/bin/sh
```

How does this work? Well, `exec` tells podman to run a specific command. We tell it
at the end, to run `/usr/bin/sh`. We recognise `-it` - this is so we attach our 
terminal to the running command.

When finished, run `exit` inside the container to return to the host shell.
The detached `TestRun` container keeps running for the next lesson.

## Conclusion

One important principle: a container doesn't need to resemble a complete desktop or 
server operating system. It only needs the runtime and dependencies required by its 
application.

## Summary

We have learned some stuff:

- Images are available remotely from public repositories
- Collections of images have names
- Images have tags
- Multiple tags can point to a single image
- Tags can be reassigned to point to newer images
- Tags can be highly specific, useful for repeated pulls

- Containers can run either attached or detached to the current terminal
- Containers can have default commands
- Container default commands can be overridden
- We can work inside a container

## Homework

- How many public image repositories can you find?
- What specialised images can you find? Can you name a specific use case for these?
- Which shell commands, operating-system utilities, and Podman commands can you
  run from inside a working container?
- Is `sh` the only shell?
- Can you get a container to echo out "Hello World" from a `run` command or from an `exec` command?
- If I didn't run using `--rm`, how would I remove a stopped container I don't want?
- For that matter, how would I start a container that I have stopped?

Here's a hint: `podman exec TestRun /usr/bin/sh -c 'which bash'`
