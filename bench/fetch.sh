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
# No other package copies in this environment: a copy of a benchmark package would hand over the answer.
python3 -m venv --without-pip "$out/venv"
python3 -m pip --python "$out/venv" install -q pytest==8.4.2 freezegun==1.5.5 pretend==1.0.9
