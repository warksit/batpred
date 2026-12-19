#!/bin/sh
# Pull Mum's hourly long-term statistics READ-ONLY from the HA recorder on the box into data/.
# The data stays local (gitignored): it is a household's heating and temperature history.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$HERE/data"
HOST=${PREDHEAT_HOST:-hassio@100.110.70.80}
for q in pull pull2; do
    out=$([ "$q" = pull ] && echo hourly.csv || echo hourly2.csv)
    ssh "$HOST" 'sudo sqlite3 "file:/config/home-assistant_v2.db?mode=ro"' < "$HERE/$q.sql" > "$HERE/data/$out"
    echo "pulled $(wc -l < "$HERE/data/$out") rows -> data/$out"
done
