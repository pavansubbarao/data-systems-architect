<?php $c = fsockopen("127.0.0.1", (int)getenv("PORT"));
fwrite($c, "GET stock\r\n"); fgets($c); $n = (int)fgets($c);
fwrite($c, "SET stock " . ($n - 1) . "\r\n"); fgets($c); echo "sold\n";
