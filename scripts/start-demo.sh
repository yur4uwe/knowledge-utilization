#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
revision=614241f622f53c4eeff9890bdc4f31cfecc418b3
snapshot="models--intfloat--multilingual-e5-small/snapshots/$revision"
source="${HF_HUB_CACHE:-$HOME/.cache/huggingface/hub}/$snapshot"
export LAB16_MODEL_CACHE="${LAB16_MODEL_CACHE:-$HOME/.cache/hub-lab16/e5}"
target="$LAB16_MODEL_CACHE/$snapshot"
mkdir -p -- "$target"

# Rancher Desktop file sharing may reject symlinks out of a snapshot directory.
# Stage real files in a narrow, read-only-at-runtime cache without downloading weights.
while read -r hash file; do
    if [[ -f "$target/$file" && ! -L "$target/$file" ]] &&
        printf '%s  %s\n' "$hash" "$target/$file" | sha256sum --check --status; then
        continue
    fi
    if [[ ! -s "$source/$file" ]]; then
        printf 'Missing cached E5 file: %s\n' "$source/$file" >&2
        exit 1
    fi
    temporary=$(mktemp -- "$target/.${file}.XXXXXX")
    trap 'rm -f -- "$temporary"' EXIT
    cp -L -- "$source/$file" "$temporary"
    if ! printf '%s  %s\n' "$hash" "$temporary" | sha256sum --check --status; then
        printf 'Cached E5 file does not match the pinned model: %s\n' "$source/$file" >&2
        exit 1
    fi
    chmod a+r -- "$temporary"
    mv -f -- "$temporary" "$target/$file"
    trap - EXIT
done <<'MODEL_FILES'
69137736cab8b8903a07fe8afaafdda25aac55415a12a55d1bffa9f581abf959 config.json
0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39 tokenizer.json
1a55775f53449dac10a2bcbc312469fac40b96d53198c407081a831f81c98477 model.safetensors
MODEL_FILES

exec docker compose --project-directory "$root" -f "$root/infra/docker-compose.yml" up --build --wait "$@"
