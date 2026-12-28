# Ruby: a gap before every line of the traced files. Used by mem_test.py.
require "json"
MODE, TRACE, AT, BLOCK = ENV["GAP_MODE"], ENV["GAP_TRACE"], ENV["GAP_AT"].to_i, ENV["GAP_BLOCK"].to_f
file = File.expand_path(ARGV.shift); $gap_steps = []
load file
world = Scenario.setup
act = lambda do |name|
  r = begin
    v = Scenario.public_send(name == "B" && Scenario.respond_to?(:b) ? :b : :a, world); ["ok", MODE && v.is_a?(String) ? v : ""]
  rescue StandardError => e then ["raised", "#{e.class}: #{e.message}"[0, 200]]
  end
  $gap_steps << { who: name, kind: "end", text: r.reject(&:empty?).join(": ") }; r
end
res, hit, late, where, n, other = {}, false, false, "", 0, nil
if MODE == "pause"
  spy = lambda do |who, stop|
    TracePoint.new(:line) do |t|
      next unless t.path.include?(TRACE) && t.path != __FILE__
      code = (File.readlines(t.path)[t.lineno - 1] || "").strip[0, 120]; spot = "#{File.basename(t.path)}:#{t.lineno}"
      if stop && n == AT
        hit = true; where = "#{spot}  #{code}"; $gap_steps << { who: "tool", kind: "pause", text: "Worker A is stopped before its next line" }
        other = Thread.new { tp = spy.call("B", false); tp.enable(target_thread: Thread.current) { res["B"] = act.call("B") } }
        late = other.join(BLOCK).nil?; $gap_steps << { who: "tool", kind: "go", text: "Worker A goes on" + (late ? ", because the other has to wait for it" : "") }
      end
      n += 1 if stop
      $gap_steps << { who: who, kind: "run", text: code, more: spot }
    end
  end
  Thread.new { spy.call("A", true).enable(target_thread: Thread.current) { res["A"] = act.call("A") } }.join
  other&.join
else MODE.split(" then ").each { |x| Thread.new { res[x] = act.call(x) }.join }
end
puts "\nGAP " + JSON.generate(hit: hit, late: late, where: where, steps: $gap_steps.last(60), outcome: JSON.generate(A: res["A"], B: res["B"], state: Scenario.observe(world).to_s))
