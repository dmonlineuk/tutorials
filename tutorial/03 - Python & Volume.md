# Python & Volume

Let's try a sample python script, and check that we can run it inside the container.
First, we should plan ahead for accessing the contents of a container, especially
anything that is created inside that we want to bring outside. 

## Persisting files created inside a container

Perhaps we should 
discuss a couple of expressions:

- immutable: this tends to be used to describe something that cannot be changed
- read-only: this normally describes media that cannot be written to

These may be read as synonyms for each other. For example, some programming languages
use constants. Generally speaking these are assignments that, once set to a value, 
they would never be unset or reset. This is thought of as _immutable_. Another example 
is considering how lists in Python can be manipulated, compared to tuples and how 
tuples are altered, or rather, how they are not. Once set, the contents of a tuple 
cannot be changed. Lists can have values overwritten, appended, removed etc.

What about read-only? Well, if we have read-only media, say for example a pre-pressed
CD-ROM, the contents of this media can never be overwritten. Is this the same thing?

Well, not really. Some Operating Systems can be described as being immutable. In this
context, the file storage can appear to be written to. For the lifetime of a logged-in 
session, new and altered files are retained, but are reset to a previous known state
once the current user logs off. But, the same storage can be rendered read-only by an
administrator, which prevents temporary changes persisting even for the lifetime of
the session.

The contents of a container can be thought of in the same way. The immutable part is
that while a container is kept in existence, the contents could be changes, but if the
container is removed and replaced, the contents revert to a state reflective of the
image the container is created from. In some cases, the contents of a container may
even be made read-only, but more on that in a later lesson.

So what are we doing today? We can start a new container from our built image, we can
write some python code and test it, but the code would only exist in the container,
and won't exist once the container is removed, nor can it be copied to a new container.

To overcome this, we can create a volume mapping, which creates a mount point inside
our container that is connected to a location in our local storage:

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

Now the container has been stopped removed (remember we used the --rm flag). Can we 
still see the shared contents?

```bash
cat ./shared/test.txt
cat ./shared/output.txt
```

What have we accomplished here? We've mapped a location on our local storage named 
`shared` inside our container. This is achieved with the flag `-v` which is followed
by the following information:

```text
-v HOST_DIRECTORY:CONTAINER_DIRECTORY:MOUNT_OPTIONS
```

By using `$(pwd)` we have built the absolute path to the new shared folder. We then
mapped this to a directory inside the container also named shared, referenced using
the absolute path `/shared`. We finally mark this with read-write permissions with
`rw` in the MOUNT_OPTIONS.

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
cat <<EOF > helloworld.py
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
mv helloworld.py /shared/helloworld.py
exit
cat ./shared/helloworld.py
```

That's great, our container has stopped and is removed, but we have kept our script
and the contents!. Let's test this with another new container:

```bash
podman run -it --rm \
  --name HelloPodman \
  -v "$(pwd)/shared:/shared:rw" \
  python:3.15-slim-trixie \
  /usr/bin/bash

mv /shared/helloworld.py .
python helloworld.py
```
