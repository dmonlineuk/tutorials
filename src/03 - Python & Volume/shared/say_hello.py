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
