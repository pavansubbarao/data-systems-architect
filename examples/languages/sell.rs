use std::{env, io::*, net::*};
fn main() {
    let mut c = TcpStream::connect(format!("127.0.0.1:{}", env::var("PORT").unwrap())).unwrap();
    let mut r = BufReader::new(c.try_clone().unwrap()); let mut s = String::new();
    c.write_all(b"GET stock\r\n").unwrap(); r.read_line(&mut s).unwrap(); s.clear(); r.read_line(&mut s).unwrap();
    let n: i64 = s.trim().parse().unwrap();
    c.write_all(format!("SET stock {}\r\n", n - 1).as_bytes()).unwrap(); r.read_line(&mut s).unwrap(); println!("sold");
}
