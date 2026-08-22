# initial setup (web dashboard) of cloudflare r2 bucket

## cloudflare r2 buckets

made bucket name: mapmanager-data
connected to domain data.mapmanager.net

https://4c39016debec686a3591a9f98c540c72.r2.cloudflarestorage.com/mapmanager-data


```
Name:
mapmanager-data

Created:
Aug 20, 2026
Location:
Eastern North America (ENAM)
s3 API: https://4c39016debec686a3591a9f98c540c72.r2.cloudflarestorage.com/mapmanager-data
```

account id:
4c39016debec686a3591a9f98c540c72

s3 api:
https://4c39016debec686a3591a9f98c540c72.r2.cloudflarestorage.com

## then

Your production access will be through:

https://data.mapmanager.net/...

## cors policy was set to

```
[
  {
    "AllowedOrigins": [
      "https://mapmanager.github.io",
      "http://localhost:5173"
    ],
    "AllowedMethods": [
      "GET",
      "HEAD"
    ]
  }
]
```

## finding and killing stale or zombie ports.

we set up cloudflare rc CORS policy to allow `http://localhost:5173`

when we run cloudscope-web with `npm run dev`, it NEEDS to be on port 5173

if port 5173 is taken, do this

### One-liner if you already know you want it gone

```
kill $(lsof -t -nP -iTCP:5173 -sTCP:LISTEN)
```

```
lsof -nP -iTCP:5173 -sTCP:LISTEN

COMMAND   PID    USER   FD   TYPE             DEVICE SIZE/OFF NODE NAME
node    67520 cudmore   30u  IPv6 0xadfc274afd4b14c1      0t0  TCP [::1]:5173 (LISTEN)
```

note the PID, then

### describe the process

```
# command line, parent, how long it has been running
ps -p 67520 -o pid,ppid,user,etime,command

# working directory (confirms which project)
lsof -a -p 67520 -d cwd
```

### kill PID

```
kill 67520
```

or

```
kill -9 67520

```

### confirm port is free

This will return nothing if port is free

```
lsof -nP -iTCP:5173 -sTCP:LISTEN
```


# then on macos cli use rclone

Cloudflare requires rclone 1.59 or later

```
(base) cudmore cloudscope-data:rclone version
rclone v1.75.0
- os/version: darwin 26.2 (64 bit)
- os/kernel: 25.2.0 (arm64)
- os/type: darwin
- os/arch: arm64 (ARMv8 compatible)
- go/version: go1.26.5
- go/linking: dynamic
- go/tags: none
```

## config rclone

was long process and chose defaults plus cloudflare and amazon s3 clone options

entered all my cloudflare secrets like: Access Key ID, Secret Access Key, and api endpoint like:

https://<<<MY_SECRET_ID>>>>.r2.cloudflarestorage.com

## start using rclone to look at cloudflare r2 bucket named "mapmanager-data"

These are basically rclone equivalent of `tree` and `ls`:

```
rclone tree cloudflare-r2:mapmanager-data

rclone lsf cloudflare-r2:mapmanager-data
```

## start uploading with rclone

using my local cloudscope-web ome.zar:

/Users/cudmore/Sites/cs_project/cloudscope-web/public/samples/diameter-sample-data.ome.zarr

```
rclone copy \
  /Users/cudmore/Sites/cs_project/cloudscope-web/public/samples/diameter-sample-data.ome.zarr \
  cloudflare-r2:mapmanager-data/my-first.ome.zarr \
  --dry-run \
  --progress
```

do an actual upload (kinda slow)

this all goes into cloudflare remote r2 in folder `my-first.ome.zarr`

```
rclone copy \
  /Users/cudmore/Sites/cs_project/cloudscope-web/public/samples/diameter-sample-data.ome.zarr \
  cloudflare-r2:mapmanager-data/my-first.ome.zarr \
  --progress
```

then check local and remote size:

```
rclone size /Users/cudmore/Sites/cs_project/cloudscope-web/public/samples/diameter-sample-data.ome.zarr

rclone size cloudflare-r2:mapmanager-data/my-first.ome.zarr
```

## to purge with rclone (DANGER)

to delete an entire OME-Zarr

use delete on the prefix instead of purge

```
rclone delete \
  cloudflare-r2:mapmanager-data/my-first.ome.zarr \
  --progress
```


# full rclone recipe

take local ome.zarr and push it to cloudflare-r2

here i am pushing to `samples/` to just match the cloudscope-web default path (when we were including the ome.zarr in the website build that we pushed to github)

## first do diameter-sample-data.ome.zarr

```
rclone copy \
  /Users/cudmore/Sites/cs_project/cloudscope-web/public/samples/diameter-sample-data.ome.zarr \
  cloudflare-r2:mapmanager-data/samples/diameter-sample-data.ome.zarr \
  --progress
```

then check the local and remote sizes:

```
rclone size \
  /Users/cudmore/Sites/cs_project/cloudscope-web/public/samples/diameter-sample-data.ome.zarr

rclone size \
  cloudflare-r2:mapmanager-data/samples/diameter-sample-data.ome.zarr
```

then, test root metadata over the actual public URL

```
curl \
  https://data.mapmanager.net/samples/diameter-sample-data.ome.zarr/zarr.json
```

like this:

```
(base) cudmore cloudscope-data:curl \
  https://data.mapmanager.net/samples/diameter-sample-data.ome.zarr/zarr.json
{
  "attributes": {},
  "zarr_format": 3,
  "node_type": "group"
}% 
```

## second, do velocity-sample-data.ome.zarr

```
rclone copy \
  /Users/cudmore/Sites/cs_project/cloudscope-web/public/samples/velocity-sample-data.ome.zarr \
  cloudflare-r2:mapmanager-data/samples/velocity-sample-data.ome.zarr \
  --progress
```

# [HOLD OFF ON THIS] now that we are on cloudflared, we can include rr30a (200 MB)

third, do two-channel-sample-data.ome.zarr

```
rclone copy \
  /Users/cudmore/Sites/cs_project/cloudscope-web/public/samples/two-channel-sample-data.ome.zarr \
  cloudflare-r2:mapmanager-data/samples/two-channel-sample-data.ome.zarr \
  --progress
```





## my original script to create a ome.zarr

uv run python ./scripts/ome_zarr/try_ome_zarr_collection_export.py  \
source=/Users/cudmore/Sites/cs_project/cloudscope-data/data-samples/two-channel-sample-data \
output=/Users/cudmore/Sites/cs_project/cloudscope-web/public/samples/two-channel-sample-data.ome.zarr