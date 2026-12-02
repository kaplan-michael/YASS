set lazy

image := shell('''
    url=$(git remote get-url origin) || exit 1
    url=${url%/}
    url=${url%.git}
    repo=${url##*/}
    owner=${url%/*}
    owner=${owner##*[:/]}
    printf 'ghcr.io/%s/%s:latest\n' "$owner" "$repo" | tr '[:upper:]' '[:lower:]'
''')

default:
    @just --list

# Build and push both architectures.
all: build login push

# Sign in to GHCR before publishing or pulling a private image.
login:
    podman login ghcr.io

# Build the amd64 and arm64 manifest on a builder with QEMU configured.
build:
    podman build --platform linux/amd64,linux/arm64 --manifest {{ quote(image) }} .

# Push the local manifest and both images to GHCR.
push:
    podman manifest push --all --rm {{ quote(image) }} {{ quote("docker://" + image) }}

# Pull the image for this machine's architecture.
pull:
    podman pull {{ quote(image) }}
