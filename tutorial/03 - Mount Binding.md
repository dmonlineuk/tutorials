# Python & Volume

Let's try a sample Python script and check that we can run it inside the container.
First, we should plan ahead for accessing the contents of a container, especially
anything that is created inside that we want to bring outside. 

## Persisting files created inside a container

An image is immutable: changing a container does not change the image it was created
from. The container itself is initially writable, so files created or changed inside
it are retained while that container exists. Removing the container discards those
writable changes, and a replacement container starts again from the original image.

Read-only is a different concept. A container or filesystem can be mounted as
read-only so that writes are prevented. This can apply to the container's filesystem
or to a specific mounted directory.

In this lesson, we will write Python code in a container. To keep the code after the
container is removed, we will connect a directory on the host to a directory inside
the container.

The `-v` option creates a bind mount. This type of volume mapping uses a host
directory and a container directory:

```text
-v HOST_DIRECTORY:CONTAINER_DIRECTORY:MOUNT_OPTIONS
```

For example, `-v "$(pwd)/shared:/shared:rw"` maps the host's `shared` directory to
`/shared` inside the container. The `rw` mount option allows reads and writes in both
directions. `$(pwd)` is expanded by the host shell to an absolute host path.

On distributions that use SELinux, such as Fedora or RHEL, Podman may require a label
suffix for host bind mounts. Use `:Z` for private, container-specific access or `:z`
for shared access. For example, `-v "$(pwd)/shared:/shared:rw,Z"` adds the private
option. Ubuntu and Arch users normally should not need this unless they have
explicitly enabled and configured SELinux. It is also not normally required in WSL.
A warning: if you suspect SELinux is causing permissions errors, make sure you
understand what `:Z` and `:z` do before blindly adding it to your binding options.

```bash
# Run this somewhere you don't mind creating your 'shared' folder, 
# such as a project folder in your home
mkdir -p shared
echo "Test File" > ./shared/test.txt

podman run -it --rm \
  --name HelloPodman \
  -v "$(pwd)/shared:/shared:rw" \
  python:3.15-slim-trixie \
  /usr/bin/bash
```

Once inside the container, test you can read the file created, and write back to the 
folder:

```bash
cat ./shared/test.txt
echo "Test from inside" > ./shared/output.txt
exit
```

The container has now stopped and been removed (remember we used the `--rm` flag).
Can we still see the shared contents?

```bash
cat ./shared/test.txt
cat ./shared/output.txt
```

What have we accomplished? The host directory `shared` and the container directory
`/shared` now refer to the same storage. Files written by either side are visible to
the other. This is a bind mount, not a Podman-managed named volume. Use `:ro`
instead of `:rw` if the container should only read the mounted files.

Important note: If our image contained a directory already named `/shared` it would
be hidden by this command. This may be desirable, for example if we have default 
data built into the image, but wish to override this with the contents from a local 
folder.

## Writing text files from the terminal

Another concept we can cover is how to write text files from the terminal. This is 
useful whenever we find ourselves without a text editor, which is common inside a
container created from a lean image. The feature we are about to use is called a
'heredoc', it uses the `cat` command, and this is the syntax:

```bash
cat <<EOF > filename.txt
This is line one
This is line two
You can have as many lines as you like
Until you mark the end of the text with the following tag:
EOF
```

What does this mean?

- `cat` - outputs the text
- `<<` - starts the heredoc
- `EOF` - is the delimiter that marks the beginning and the end of the text
- `> filename.txt` - tells `cat` to send the text from the heredoc into a file
- All the text between the line starting with `cat` and the second `EOF` - the content for the file

Note you can also use `>>` in place of the `>` if you want to append to the file instead
of overwriting the existing contents.

If you don't want to make use of heredocs, and you have access to a preferred text 
editor, feel free to create the files from the snippets and have them shared with 
your container using the shared directory demonstrated in this lesson.

## Creating a file inside the container

How can we make this work for us? Let's create a starting python script inside our 
container:

```bash
podman run -it --rm \
  --name HelloPodman \
  -v "$(pwd)/shared:/shared:rw" \
  python:3.15-slim-trixie \
  /usr/bin/bash

# Inside the container
cat <<'EOF' > helloworld.py
def say_hello():
    print("Hello World!")

if __name__ == "__main__":
    say_hello()
EOF

python helloworld.py
```

If done correctly, the container should output the string "Hello World!". Let's move
our script outside the container so we don't lose it when we exit:

```bash
cp helloworld.py /shared/helloworld.py
exit
cat ./shared/helloworld.py
```

That's great, our container has stopped and been removed, but we have kept our script
and its contents! Let's test this with another new container:

```bash
podman run -it --rm \
  --name HelloPodman \
  -v "$(pwd)/shared:/shared:rw" \
  python:3.15-slim-trixie \
  /usr/bin/bash

cp /shared/helloworld.py .
python helloworld.py
exit
```

`exit` returns you to the host shell for the image builds below.

## Project Planning

At this point we have the tools and skills to plan out our project environment:

- We can create a custom starting image with diagnostic and debugging tools
- We can set up a development environment with its own image using development tools
- We can share scripts and files into and out of our containers

Development tools would include 
- something for source control, such as git
- a text editor such as nano or vim

The specifics of development workflows are out of scope for this tutorial. It is
acknowledged that developers work best when, through experience, they find their own
work flows organically.

For tutorial purposes we are developing on the basic Hello World python script. We will
write the script inside our development container, share this with the host via our
mount binding to `shared`, then COPY these into our production image.

## Development Image

We shall name this container HWDev. The image name shall be hwdev:0.1.0. It will include
a text editor along with procps. I've chosen vim, but feel free to use your own preference.

```text
FROM python:3.15-slim-trixie

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
    procps \
    vim \
    && rm -rf /var/lib/apt/lists/*
```

Our build command:

```bash
podman build \
  -t hwdev:0.1.0 \
  .
```

Our run command (note we shall omit `--rm` for this since we don't need to remove it when it stops):

```bash
podman run -it \
  --name HWDev \
  -v "$(pwd)/shared:/shared:rw" \
  hwdev:0.1.0 \
  /bin/bash
```

Once inside, use your chosen text editor to develop inside. Create this file as `say_hello.py`:

```python
from pathlib import Path

def say_hello(
    name: str
):
    print(f"Hello, {name}!")

def get_name(
    path: Path
):
    try:
        name = path.read_text().strip()
    except FileNotFoundError:
        name = 'Unknown'
    return name

if __name__ == "__main__":
    name = get_name(Path('/data/name.txt'))
    say_hello(name)
```

Note we are now pulling a name from a text file at location `/data/name.txt`, so let's
create that as well:

```bash
mkdir /data
echo World > /data/name.txt
```

If we run this script, we should get `Hello, World!`:

```bash
python say_hello.py
```

```text
Hello, World!
```

What is the use-case here? We are able to use external data to alter the way a script
performs work. In this case, should we bind `/data` to a local folder that contains
`name.txt` we can then alter the contents of the file and change how the script 
behaves. Let's test this:

```bash
echo Dan > /data/name.txt
python say_hello.py
```

Great! Let's copy this file before stopping the container:

```bash
cp say_hello.py /shared/
exit
```

## Production Image

We shall name this container HWProd. The image name shall be hwprod:0.1.0. We do not need
the text editor, but we do want to include our new script, and a way to execute it. Another
problem needs to be addressed - can we hold multiple container files together? Yes! The 
podman and docker engines both accept the `-f` flag so we can point them to different files.

We should rename our existing `Containerfile` as `Containerfile.dev` and create a new one
named `Containerfile.prod`:

```text
FROM python:3.15-slim-trixie

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
    procps \
    && rm -rf /var/lib/apt/lists/*

COPY ./shared/say_hello.py say_hello.py

ENTRYPOINT ["python"]

CMD ["say_hello.py"]
```

We're introducing some new ideas here: 

COPY - copies application files into the image
ENTRYPOINT - specifies what is to execute when the container starts
CMD - defines the arguments for the ENTRYPOINT

So, after installing procps, we copy our new script from the shared folder, then
define what is to run upon start. We can build this and run to see what happens.
This time, we can use the `--rm` flag since the container need only stay around
for the test. The image is always the same so losing changes when we stop is not
a concern, unlike our development container.

```bash
podman build \
  -t hwprod:0.1.0 \
  -f Containerfile.prod \
  .

mkdir data
echo Sandra > data/name.txt

podman run --rm \
  --name HWProd \
  -v "$(pwd)/data:/data:rw" \
  hwprod:0.1.0 
```

The result should be `Hello, Sandra!` and the container exits gracefully, removing
itself from the list:

```bash
podman ps -a
```

```text
CONTAINER ID  IMAGE                         COMMAND               CREATED         STATUS                     PORTS                             NAMES
3bd7c86afb1d  localhost/hwdev:0.1.0         /bin/bash             13 minutes ago  Exited (0) 12 minutes ago                                    HWDev
```

But, if you alter the name.txt file, notice the change:

```bash
echo Monica > data/name.txt

podman run --rm \
  --name HWProd \
  -v "$(pwd)/data:/data:rw" \
  hwprod:0.1.0 
```

## Conclusion

Bind mounts let us connect host storage directly to a container directory. They are
useful for development because source files and test data remain available when a
container is replaced.

This lesson also demonstrated two container roles. The development container
contains editing tools and shares application files with the host. The production
container contains only the runtime, application files, and deliberately selected
dependencies. `COPY`, `ENTRYPOINT`, and `CMD` place the application into the image
and define what it executes at startup.

## Summary

- Bind mounts persist files outside a container.
- `:rw` allows reading and writing; `:ro` prevents writes through the mount.
- Mounting a host directory over a container directory hides the directory's original
  contents inside the container.
- Heredocs provide a way to create text files without a text editor.
- Development containers can include tools that production containers omit.
- `COPY` adds files to an image at build time.
- `ENTRYPOINT` defines the executable and `CMD` provides its default arguments.

## Homework

- Create a bind mount and confirm that a file written by the container appears on
  the host.
- Repeat the exercise with `:ro`. Which operations succeed and which are rejected?
- Try creating a file that contains your own name. How would you modify
  `say_hello.py` to read it?
- Add a shell prompt or your preferred text editor to a development image.
- Build a second production image that omits `procps`. Compare the resulting image
  sizes.
- Change the production bind mount from `:rw` to `:ro` and explain why this is
  appropriate or inappropriate for that example.
