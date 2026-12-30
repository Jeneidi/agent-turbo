#!/bin/sh
# Download the public inputs into $1. Nothing here is redistributed in this repo.
set -eu
out=${1:?usage: fetch.sh DATA_DIR}
mkdir -p "$out/loghub" "$out/repos"
rev=dd61d0952749ee7963bde24220d1be5ede023033
for s in Android Apache BGL HDFS HPC Hadoop HealthApp Linux OpenSSH OpenStack Proxifier Spark Thunderbird Zookeeper; do
  curl -sfL --retry 6 --retry-all-errors "https://raw.githubusercontent.com/logpai/loghub/$rev/$s/${s}_2k.log" -o "$out/loghub/$s.log"
done
while read -r name repo tag; do
  [ -d "$out/repos/$name" ] || git -c advice.detachedHead=false clone -q --depth 1 --branch "$tag" "https://github.com/$repo" "$out/repos/$name"
  rm -rf "${out:?}/repos/$name/.git"
done <<'LIST'
semver python-semver/python-semver 3.0.2
sortedcontainers grantjenks/python-sortedcontainers v2.4.0
tomli hukkin/tomli 2.0.1
more-itertools more-itertools/more-itertools v10.2.0
inflection jpvanhal/inflection 0.5.1
tabulate astanin/python-tabulate v0.9.0
parse r1chardj0n3s/parse 1.20.1
cachetools tkem/cachetools v5.3.3
boltons mahmoud/boltons 24.0.0
sqlparse andialbrecht/sqlparse 0.5.0
click pallets/click 8.1.7
mistune lepture/mistune v3.0.2
xmltodict martinblech/xmltodict v0.13.0
LIST
# Real form pages and records by other people (FormFactory, arXiv 2506.01520). Its repo names no licence, so nothing of it is copied here.
if [ ! -d "$out/formfactory" ]; then
  git clone -q --filter=blob:none --no-checkout https://github.com/formfactory-ai/formfactory "$out/formfactory"
  git -C "$out/formfactory" sparse-checkout set --no-cone /templates/ /data/data1/ /data/data2/
  git -C "$out/formfactory" -c advice.detachedHead=false checkout -q b7ef0d669d77d2afd41ff4d51ab31becbdeff30b
  rm -rf "${out:?}/formfactory/.git"
fi
# The published runs used Python 3.12. No other package copies in this environment: a copy of a benchmark package would hand over the answer.
if command -v uv >/dev/null; then
  uv venv -q --clear --python 3.12 "$out/venv"
  uv pip install -q --python "$out/venv/bin/python" pytest==9.2.0 freezegun==1.5.5 pretend==1.0.9
else
  python3.12 -m venv --clear "$out/venv"
  "$out/venv/bin/python" -m pip install -q pytest==9.2.0 freezegun==1.5.5 pretend==1.0.9
fi
