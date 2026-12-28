use std::sync::atomic::{AtomicI64, Ordering::SeqCst};
struct Wallet { balance: AtomicI64 }
fn spend(w: &Wallet, x: i64) -> bool {
    if cfg!(safe) { return w.balance.fetch_update(SeqCst, SeqCst, |b| (b >= x).then(|| b - x)).is_ok(); }
    if w.balance.load(SeqCst) < x { return false; }
    w.balance.fetch_sub(x, SeqCst);
    true
}
#[no_mangle] pub extern "C" fn gap_setup() -> *mut Wallet { Box::into_raw(Box::new(Wallet { balance: AtomicI64::new(10) })) }
#[no_mangle] pub extern "C" fn gap_a(w: *mut Wallet) { spend(unsafe { &*w }, 7); }
#[no_mangle] pub extern "C" fn gap_observe(w: *mut Wallet, out: *mut u8, n: usize) {
    let s = format!("balance {}\0", unsafe { &*w }.balance.load(SeqCst)); let k = s.len().min(n); unsafe { std::ptr::copy_nonoverlapping(s.as_ptr(), out, k) }
}
