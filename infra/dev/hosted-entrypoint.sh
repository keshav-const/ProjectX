#!/bin/sh
set -eu
umask 077
# A platform may mount a volume as root-owned. Create only our private subdir.
# Never recursively change permissions or follow a configured path.
test ! -L /var/lib/projectx
test ! -L /var/lib/projectx/phase3
install -d -m 0700 -o projectx -g projectx /var/lib/projectx/phase3
exec gosu projectx node /app/infra/dev/hosted-acceptance.mjs
