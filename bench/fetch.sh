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
while read -r name repo commit _; do             # by commit, because a tag can be moved
  [ -d "$out/repos/$name" ] && continue
  git init -q "$out/repos/$name.part"
  git -C "$out/repos/$name.part" fetch -q --depth 1 "https://github.com/$repo" "$commit"
  git -C "$out/repos/$name.part" -c advice.detachedHead=false checkout -q FETCH_HEAD
  rm -rf "${out:?}/repos/$name.part/.git"
  mv "$out/repos/$name.part" "$out/repos/$name"
done <<'LIST'
semver python-semver/python-semver ec9348aefd8e9f287f451fcf2e837621a40e3ca4 3.0.2
sortedcontainers grantjenks/python-sortedcontainers a1f52d6713dd2c2713a881d4f4d86ed68ff71cab v2.4.0
tomli hukkin/tomli 36ef51d6a5a55e0eca077b58695390d041061bd4 2.0.1
more-itertools more-itertools/more-itertools 1e0e6621ec8726dc7a21110e2e37985d5e051981 v10.2.0
inflection jpvanhal/inflection b00d4d348b32ef5823221b20ee4cbd1d2d924462 0.5.1
tabulate astanin/python-tabulate bf58e37e6b35e3cc9a0bd740f752abfd32b6e6f8 v0.9.0
parse r1chardj0n3s/parse e0c19dcf7b8192630fcf4692c771860585b669e8 1.20.1
cachetools tkem/cachetools 1fcadea96ce67d499965b085f0b0b2253b78bb80 v5.3.3
sqlparse andialbrecht/sqlparse ddbd0ec3592545c914fe71e47118c04582d8bfb0 0.5.0
mistune lepture/mistune f997c86335d8a5d8435aac08b66ed3cba9381b51 v3.0.2
xmltodict martinblech/xmltodict 096db4ad337e4168ef891551814cdd829716192b v0.13.0
funcy Suor/funcy 13fac0037c109a9e4649fc8ee343be17647f7407 2.0
jmespath jmespath/jmespath.py e600d11e5d4e90b0d7f67882756fffc90a52eb36 1.0.1
schema keleshev/schema 09c00eda9599e53f7e6b84d7c91ecd3b42f71772 v0.7.5
toolz pytoolz/toolz 07f30a9c75e07a4b7095d0ec93ba4e963504f259 1.0.0
pyrsistent tobgu/pyrsistent 827c5c8f6135ee4977ea96e507367904689a2397 v0.20.0
idna kjd/idna 1d365e17e10d72d0b7876316fc7b9ca0eebdd38d v3.7
tinydb msiemens/tinydb 429b27a513f0ad301632379e55667dd99865fb16 v4.8.0
itsdangerous pallets/itsdangerous 096c8d42545d3b68ea21a4f890fb2b2d8979c0bd 2.2.0
pathspec cpburnz/python-pathspec 6485791e1b5cf2ef4e756ae392fa80f2c5045d4c v0.12.1
webcolors ubernostrum/webcolors bb8768639c57167c99b14ce65a42ce400ba8438d 24.6.0
uritemplate python-hyper/uritemplate 1f7fa333075527f777717a103af25e7e18a8522b 4.1.1
simpleeval danthedeckie/simpleeval 0e173c81cf07e9dcd0f4a7183a495723c71d4a99 0.9.13
voluptuous alecthomas/voluptuous dcaaf3dd68be156253518a045feb1c4172dbd2d5 0.15.2
deepmerge toumorokoshi/deepmerge 98ec8c11a712d7791877cb3171eab0094ec5aab2 v1.1.1
ordered-set rspeer/ordered-set d921651b2737f5cfe711868fab558a8ef79e26ca release/4.1.0
mergedeep clarketm/mergedeep ab871aff9eccb5e1bf0ea237c3cff8f6787ebc56 v1.3.4
colorama tartley/colorama 3de9f013df4b470069d03d250224062e8cf15c49 0.4.6
unidiff matiasb/python-unidiff ab8fcd4fce0c5e75dd016e4f1df19faed1333810 v0.7.5
munch Infinidat/munch ce6d843b3f6c88ceb17cd0a2dab9f5ebdbf4f728 4.0.0
smmap gitpython-developers/smmap 256c5a21de2d14aca02c9689d7d63f78c4e0ef61 v5.0.1
parsedatetime bear/parsedatetime c55337589ee582813182b74f2d3ae80e2fcd9738 v2.6
editables pfmoore/editables 2331418af764ef203959327354335c431978e70d 0.5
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
