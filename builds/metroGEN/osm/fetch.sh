#!/bin/sh
# Descarga las líneas de metro (route=subway) de las 6 ciudades desde Overpass (OpenStreetMap, ODbL).
# Después: python -I convert.py <carpeta> ../cities.json   (y preview.py para revisarlas)
# Si Overpass responde 502 / "at capacity", esperar y repetir esa ciudad.
mkdir -p raw
for c in "barcelona 41.30,2.05,41.50,2.27" "paris 48.75,2.20,48.97,2.50" "london 51.40,-0.62,51.72,0.30" \
         "newyork 40.50,-74.06,40.92,-73.70" "berlin 52.40,13.15,52.62,13.65" "madrid 40.22,-3.90,40.56,-3.40"; do
	set -- $c
	q="[out:json][timeout:120];rel[route=subway]($2);out body;node(r);out body qt;"
	curl -s -m 180 -A "metro-map-generator/1.0" --data-urlencode "data=$q" https://overpass-api.de/api/interpreter -o raw/$1.json
	echo $1 $(wc -c < raw/$1.json)
	sleep 15
done
