#!/bin/sh
# Download the public inputs into $1. Nothing here is redistributed in this repo.
set -eu
out=${1:?usage: fetch.sh DATA_DIR}
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$out/loghub" "$out/repos" "$out/open"
rev=dd61d0952749ee7963bde24220d1be5ede023033
for s in Android Apache BGL HDFS HPC Hadoop HealthApp Linux Mac OpenSSH OpenStack Proxifier Spark Thunderbird Windows Zookeeper; do
  curl -sfL --retry 6 --retry-all-errors "https://raw.githubusercontent.com/logpai/loghub/$rev/$s/${s}_2k.log" -o "$out/loghub/$s.log"
done
for f in movies.json birdstrikes.csv disasters.csv airports.csv github.csv seattle-weather.csv us-employment.csv stocks.csv cars.json gapminder.json flights-airport.csv barley.json co2-concentration.csv penguins.json political-contributions.json unemployment-across-industries.json; do
  curl -sfL --retry 6 --retry-all-errors "https://raw.githubusercontent.com/vega/vega-datasets/d6a5c4ab725e0985001731c47080aab0679c077c/data/$f" -o "$out/open/$f"
done
for f in apache_logs nginx_logs; do
  curl -sfL --retry 6 --retry-all-errors "https://raw.githubusercontent.com/elastic/examples/6d86454ebb7a850bcd7e80abe86fe683370018a6/Common%20Data%20Formats/$f/$f" -o "$out/open/$f"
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
sqlparse andialbrecht/sqlparse 0.5.0
mistune lepture/mistune v3.0.2
xmltodict martinblech/xmltodict v0.13.0
funcy Suor/funcy 2.0
jmespath jmespath/jmespath.py 1.0.1
schema keleshev/schema v0.7.5
toolz pytoolz/toolz 1.0.0
pyrsistent tobgu/pyrsistent v0.20.0
idna kjd/idna v3.7
tinydb msiemens/tinydb v4.8.0
itsdangerous pallets/itsdangerous 2.2.0
pathspec cpburnz/python-pathspec v0.12.1
webcolors ubernostrum/webcolors 24.6.0
uritemplate python-hyper/uritemplate 4.1.1
simpleeval danthedeckie/simpleeval 0.9.13
voluptuous alecthomas/voluptuous 0.15.2
deepmerge toumorokoshi/deepmerge v1.1.1
ordered-set rspeer/ordered-set release/4.1.0
mergedeep clarketm/mergedeep v1.3.4
colorama tartley/colorama 0.4.6
unidiff matiasb/python-unidiff v0.7.5
munch Infinidat/munch 4.0.0
smmap gitpython-developers/smmap v5.0.1
parsedatetime bear/parsedatetime v2.6
editables pfmoore/editables 0.5
LIST
# these tests need a file that the repo does not have, or hypothesis, which would install a copy of sortedcontainers
rm -rf "${out:?}/repos/toolz/bench" "${out:?}/repos/jmespath/extra" "${out:?}/repos/pyrsistent/tests/hypothesis_vector_test.py"
# Real form pages and records by other people (FormFactory, arXiv 2506.01520). Its repo names no licence, so nothing of it is copied here.
if [ ! -d "$out/formfactory" ]; then
  git clone -q --filter=blob:none --no-checkout https://github.com/formfactory-ai/formfactory "$out/formfactory"
  git -C "$out/formfactory" sparse-checkout set --no-cone /templates/ /data/data1/ /data/data2/
  git -C "$out/formfactory" -c advice.detachedHead=false checkout -q b7ef0d669d77d2afd41ff4d51ab31becbdeff30b
  rm -rf "${out:?}/formfactory/.git"
fi
# Exercism tasks as collected by Aider (MIT)
if [ ! -d "$out/polyglot" ]; then
  git clone -q --filter=blob:none --no-checkout https://github.com/Aider-AI/polyglot-benchmark "$out/polyglot"
  git -C "$out/polyglot" sparse-checkout set --no-cone /python/
  git -C "$out/polyglot" -c advice.detachedHead=false checkout -q 7e0611e77b54e2dea774cdc0aa00cf9f7ed6144f
  rm -rf "${out:?}/polyglot/.git"
fi
# The published runs used Python 3.12. No other package copies in this environment: a copy of a benchmark package would hand over the answer.
if command -v uv >/dev/null; then
  uv venv -q --clear --python 3.12 "$out/venv"
  uv pip install -q --no-deps --python "$out/venv/bin/python" -r "$here/requirements.txt"
else
  python3.12 -m venv --clear "$out/venv"
  "$out/venv/bin/python" -m pip install -q --no-deps -r "$here/requirements.txt"
fi
# Real GitHub issues from SWE-rebench (CC BY 4.0), each with its own environment. Needs uv.
# Only those of the final test. For the development ones: python3 bench/issues.py DATA_DIR
python3 "$here/issues.py" "$out" $(cd "$here" && python3 -B -c "import tasks; print(*tasks.SPLIT['final']['issue'])")
