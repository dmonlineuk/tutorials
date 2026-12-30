# Custom Image

How might I meaningfully work with a container? Do I have all the tools at my
disposal that I might reasonably need to debug my app? What about dependencies?

Customising an image is done using a Dockerfile or a Containerfile. Podman commonly
uses `Containerfile` first and Docker commonly uses `Dockerfile` first. Both engines
can also use the other filename when it is specified explicitly with an option such
as `-f`, so there is no need to rename the file unless your chosen engine requires
an explicit filename.

## We have python, bash, but not ps or top?

This is where we come in from tutorial 01 - we can interact with a potentially buggy
container, but what tools do we have?

```bash
podman exec -it TestRun /usr/bin/bash
```

Great, so we have bash. Can we use `ps` or `top`?

```text
root@d35c41abeadf:/# ps
bash: ps: command not found
root@d35c41abeadf:/# top
bash: top: command not found
```

Ah, so no. How do we get these installed? We're using Debian Trixie, this uses 
`apt-get`, and we are root, so...

```bash
apt-get update \
  && apt-get install -y procps
```

Perfect! So, we can now use these tools: `ps` and `top`. But where do we have this
command executed? Of course we can attempt to run this inside the interactive shell,
but is this the correct way to approach this? Maybe not. Later, we are going to
deploy our application in such a way that would not give us read-write access to the
storage inside the container, plus it's also inconvenient to install tools this way
if we're using them repeatedly in different containers. So what's the recommended
process?

Run `exit` inside the container to return to the host shell before building
the image below. The detached `TestRun` container remains running.

## Containerfile

Take a look at this Containerfile:

```text
FROM python:3.15-slim-trixie

RUN apt-get update && apt-get install -y procps
```

This is telling our container image builder to pull (FROM) an image then run (RUN) 
commands. Shall we see what this does? If we have created our Containerfile in our 
current directory, we should be able to build this quite simply:

```bash
podman build .
```

```text
STEP 1/2: FROM python:3.15-slim-trixie
STEP 2/2: RUN apt-get update && apt-get install -y procps
...
```

Reading through the entire output will help us identify any issues, but assuming 
everything has worked, we have a new image:

```bash
podman image list
```

```text
REPOSITORY                       TAG                 IMAGE ID      CREATED         SIZE
<none>                           <none>              82fa99161e58  12 seconds ago  152 MB
docker.io/library/python         slim-trixie         b712a21e16c4  45 hours ago    128 MB
docker.io/library/python         slim                b712a21e16c4  45 hours ago    128 MB
docker.io/library/python         3.15.3-slim-trixie  b712a21e16c4  45 hours ago    128 MB
docker.io/library/python         3.15-slim-trixie    b712a21e16c4  45 hours ago    128 MB
```

What do we see? Our original image is still there, untouched. We have a new image, it is
larger in size, but it has no name or tag.

First, why has it grown so large? We have performed two apt-get actions inside the
container: `update` and `install`. Of course, we expect `install` to add to the image
size as the added code must take up some space on the filesystem. But what about
`update`? Before we perform this action, the build process has no insight about what
packages are available to install, therefore the `install` would fail. Crucially, the
`update` downloads and caches package-index information. In this example, that metadata
accounts for most of the extra size.

Now let's address the name and tag issue. We haven't given our project a name yet. We
have been naming our container runs TestApp, but maybe now we should give it a formal
name? Of course, if we're following this tutorial with our own project and use case
in mind we can use any name we like. We can also use semantic versions for tags.
Latest is also a good tag to use, but remember from tutorial 01 that tags can be
redirected and having permanent tags alongside temporary ones is best practice. We're
going to use `hello_podman:0.1.0` here. Replace `IMAGE_ID` with the ID of
your newly built image from `podman image list`; the ID in the example output
above will be different:

```bash
podman tag IMAGE_ID \
  hello_podman:0.1.0

podman tag IMAGE_ID \
  hello_podman:latest

podman image list
```

```text
REPOSITORY                       TAG                 IMAGE ID      CREATED         SIZE
localhost/hello_podman           0.1.0               82fa99161e58  13 minutes ago  152 MB
localhost/hello_podman           latest              82fa99161e58  13 minutes ago  152 MB
```

So, we can add multiple tags to our image, and get `latest` and `0.1.0` to point to the 
same image.

But, we also see the image size has grown to 152 MB, the original base image is only 128 
MB. Can we improve this? Our next target is image version 0.1.1. Let's see if we can:

1. Amend the Containerfile to reduce the image size, and 
2. Tag our image during the build.

Our new Containerfile:

```text
FROM python:3.15-slim-trixie

RUN apt-get update
RUN apt-get install -y --no-install-recommends procps
```

According to some sources, `--no-install-recommends` prevents apt-get from installing 
recommended packages that aren't strictly required. We can try this for version 0.1.1
and see what happens...

```bash
podman build \
  -t hello_podman:0.1.1 \
  .

podman image list
```

```text
REPOSITORY                       TAG                 IMAGE ID      CREATED         SIZE
localhost/hello_podman           0.1.1               fb56e01ae25c  5 seconds ago   152 MB
localhost/hello_podman           0.1.0               82fa99161e58  26 minutes ago  152 MB
localhost/hello_podman           latest              82fa99161e58  26 minutes ago  152 MB
```

Great, so the build is successful, and we have a new IMAGE ID, but `latest` still points to 
the older image, let's fix:

```bash
podman tag hello_podman:0.1.1 \
  hello_podman:latest

podman image list
```

```text
REPOSITORY                       TAG                 IMAGE ID      CREATED         SIZE
localhost/hello_podman           0.1.1               fb56e01ae25c  2 minutes ago   152 MB
localhost/hello_podman           latest              fb56e01ae25c  2 minutes ago   152 MB
localhost/hello_podman           0.1.0               82fa99161e58  29 minutes ago  152 MB
```

That's better. But, we also see my suspicions are correct - there has been no reduction in image size. So, can we go further? Take a look at this new Containerfile:

```text
FROM python:3.15-slim-trixie

RUN apt-get update
RUN apt-get install -y --no-install-recommends procps
RUN rm -rf /var/lib/apt/lists/*
```

This technique of running `rm -rf /var/lib/apt/lists/*` to remove the package-index
metadata is specific to removing package-index data with `apt-get`. It does not
apply to every package manager or every image-size problem. Cache cleanup addresses
temporary build-time data, while `--no-install-recommends` and choosing only
required tools address unnecessary package dependencies. These are separate concerns,
and reducing the number or size of filesystem layers is one more possible optimisation
rather than the only reason to minimise an image.

While we are at it, can we add more than one tag per build?

```bash
podman build \
  -t hello_podman:0.1.2 \
  -t hello_podman:latest \
  .

podman image list
```

```text
REPOSITORY                       TAG                 IMAGE ID      CREATED         SIZE
localhost/hello_podman           0.1.2               4f2b5a873b49  14 seconds ago  152 MB
localhost/hello_podman           latest              4f2b5a873b49  14 seconds ago  152 MB
localhost/hello_podman           0.1.1               fb56e01ae25c  6 minutes ago   152 MB
localhost/hello_podman           0.1.0               82fa99161e58  32 minutes ago  152 MB
```

That's good, so tagging `latest` as well as the semantic version works, but still no change 
to the image size. Oh well, but at least we get to see version, tagging and building 
iterations. Is there anything else we can do?

Let's try one more optimisation to our Containerfile:

```text
FROM python:3.15-slim-trixie

RUN apt-get update \
    && apt-get install -y --no-install-recommends procps \
    && rm -rf /var/lib/apt/lists/*
```

The reason is that Docker/Podman image builds produce filesystem layers. Combining these
commands into one RUN instruction means the package installation and removal of the package
lists happen in the same layer. Otherwise, deleting files in a subsequent layer doesn't
necessarily remove their contribution to the overall image size. The final total image size
will of course depend on many factors, such as the local engine, base image, cache, and
package manager.

Has this worked?

```bash
podman build \
  -t hello_podman:0.1.3 \
  -t hello_podman:latest \
  .

podman image list
```

```text
REPOSITORY                       TAG                 IMAGE ID      CREATED            SIZE
localhost/hello_podman           0.1.3               7b505344cab2  7 seconds ago      130 MB
localhost/hello_podman           latest              7b505344cab2  7 seconds ago      130 MB
localhost/hello_podman           0.1.2               4f2b5a873b49  58 minutes ago     152 MB
localhost/hello_podman           0.1.1               fb56e01ae25c  About an hour ago  152 MB
```

Yes! We finally have a reduced image size, saving us 22 MB of image space. We can further confirm these filesystem layers with the following commands:

```bash
podman history hello_podman:0.1.2
podman history hello_podman:0.1.3
```

These commands display the layers as they have been built, with the latest shown 
first above the older layers. We can see clearly here that the solo 
`RUN apt-get update` command creates a layer of size 21.7 MB, and the next layer 
which contains the installed `procps` adds another 2 MB, which is not reduced by 
the subsequent commands. For the composite command however, the `rm` command runs 
in the same layer build, resulting in our overall added size of only 2 MB. 

Please note: image sizes displayed by Podman are useful for comparing your builds 
in the same environment, but shouldn't be treated as precise measurements of the 
actual additional storage consumed. Shared layers and compression complicate that 
calculation.

But we haven't yet tested our images to see if the tools exist! Let's check this 
out now:

```bash
podman stop TestRun

# To confirm removal of TestRun
podman ps -a
```

`--rm` should automatically remove the stopped container. If it was started
without `--rm` and still exists, remove it with:

```bash
podman rm TestRun
```

Using `podman ps -a` will display all containers, even any that have been stopped.
Use this to ensure any containers that are done with are not kept around. It is also
required if you intend to replace an existing container with one having the same name.

```bash
podman run -d --rm \
  --name HelloPodman \
  hello_podman:0.1.3 \
  /bin/sh -c 'sleep 86400'

podman exec -it \
  HelloPodman \
  /usr/bin/bash
```

```text
root@c1b442be8aba:/# ps
    PID TTY          TIME CMD
      3 pts/0    00:00:00 bash
      4 pts/0    00:00:00 ps
root@c1b442be8aba:/# top
top - 01:02:25 up 51 days,  8:04,  0 users,  load average: 0.24, 0.17, 0.11
Tasks:   4 total,   1 running,   3 sleeping,   0 stopped,   0 zombie
%Cpu(s):  0.1 us,  0.2 sy,  0.0 ni, 99.8 id,  0.0 wa,  0.0 hi,  0.0 si,  0.0 st 
MiB Mem :  15469.6 total,   6454.5 free,   1255.3 used,   8104.3 buff/cache     
MiB Swap:   4096.0 total,   4096.0 free,      0.0 used.  14214.3 avail Mem 

    PID USER      PR  NI    VIRT    RES    SHR S  %CPU  %MEM     TIME+ COMMAND                                                                                                                                                               
      1 root      20   0    2680   1932   1820 S   0.0   0.0   0:00.00 sh                                                                                                                                                                    
      2 root      20   0    3020   1972   1864 S   0.0   0.0   0:00.00 sleep                                                                                                                                                                 
      3 root      20   0    4760   4024   3420 S   0.0   0.0   0:00.00 bash                                                                                                                                                                  
      5 root      20   0    7840   5296   3192 R   0.0   0.0   0:00.00 top 
```

Pressing `q` will close top. We now have the ability to see the tools working, and 
we're in a good place to debug any stalled processes inside our container. This is
of course a contrived example, and an advanced user may not need these specific tools if 
they are familiar with the contents of their image and the code it is running, but this 
helps any new user to understand what is happening when they run a container. 

When finished, run `exit` inside the container to return to the host. Then
stop the detached container so its name is free for the next lesson:

```bash
podman stop HelloPodman
```

Because it was started with `--rm`, it is removed when stopped.

Let's try testing and running some python code in the next tutorial.

## Conclusion

One important principle: containers can contain the specific tools and dependencies
required for the job they are designed for. Developers have tight control of these. 
The tools added during this tutorial are a demonstration of this. Depending on the
use-case, some developers may remove these tools. Sometimes diagnostics and
debugging tools may be justified in production images when they do not create an
unacceptable attack surface or size cost.

## Summary

We have learned some stuff:

- We can build our own images
- We can tag our own images, and even reassign tags
- We can follow best-practices around minimising image size
- We have control over what our own image contains

## Homework

- Can you find an image that has the tools `procps` already installed?
- Can you install your own favourite tools into a container image?
- Can you assign your own tags to an image you've created?
- Can you re-tag an image you've pulled?

Here's a hint: `podman tag xxxx newname:version`
