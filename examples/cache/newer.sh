# Puts a copy in the cache only if it is newer than what is there. Nobody deletes, so an old copy can never come back.
newer() { redis-cli -p $PORT2 eval "local old = tonumber(redis.call('hget', KEYS[1], 'version') or 0) if tonumber(ARGV[2]) > old then redis.call('hset', KEYS[1], 'amount', ARGV[1], 'version', ARGV[2]) end return 1" 1 price:1 "$1" "$2" >/dev/null; }
