require_relative "bank"
module Scenario
  def self.setup = Bank.new(false)
  def self.a(w) = w.take(7)
  def self.observe(w) = "balance #{w.n}"
end
