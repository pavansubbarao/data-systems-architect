class Counter {
  int stock = 1; final boolean safe; Counter(boolean safe) { this.safe = safe; }
  String sell() { if (!safe) return take(); synchronized (this) { return take(); } }
  String take() {
    if (stock < 1) return "sold out";
    stock = stock - 1;
    return "sold";
  }
}
