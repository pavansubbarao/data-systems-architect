require "socket"
c = TCPSocket.new("127.0.0.1", ENV["PORT"])
c.write "GET stock\r\n"; c.gets; n = c.gets.to_i
c.write "SET stock #{n - 1}\r\n"; c.gets; puts "sold"
