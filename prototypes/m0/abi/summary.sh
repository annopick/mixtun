#!/bin/sh
set -eu
export LC_ALL=C
sort -t, -k8,8n "${1:-raw.csv}" | awk -F, '
$1!="sample" {
 k=$3 "/" $4 "/" $5
 d=$7/$6-$8
 if ($6!=1048576 || d>0.000006 || d< -0.000006 ||
     slot[$1,$2]++ || seen[$1,k]++ || position[$2,k]++) bad=1
 if (!n[k]) groups++
 v[k,++n[k]]=$8
}
END {
 if(bad || NR!=145 || groups!=12) exit 1
 for(k in n){
 if(n[k]!=12) exit 1
 printf "%s %.3f %.3f %.3f\n",k,v[k,1],(v[k,6]+v[k,7])/2,v[k,12]
 }
}'
