import java.io.*; import java.net.*;
class Sell { public static void main(String[] a) throws Exception {
  var c = new Socket("127.0.0.1", Integer.parseInt(System.getenv("PORT"))); var r = new BufferedReader(new InputStreamReader(c.getInputStream())); var o = c.getOutputStream();
  o.write("GET stock\r\n".getBytes()); r.readLine(); int n = Integer.parseInt(r.readLine());
  o.write(("SET stock " + (n - 1) + "\r\n").getBytes()); r.readLine(); System.out.println("sold"); } }
