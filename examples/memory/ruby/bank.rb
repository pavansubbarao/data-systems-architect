class Bank
  attr_reader :n
  def initialize(safe) = (@n, @lock, @safe = 10, Mutex.new, safe)
  def take(x)
    return @lock.synchronize { spend(x) } if @safe
    spend(x)
  end
  def spend(x)
    return "refused" if @n < x
    @n -= x
    "paid"
  end
end
