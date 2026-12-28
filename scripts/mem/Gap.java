// Java, Kotlin, Scala: a gap before every line of the traced classes. Used by mem_test.py.
// GapDriver runs the scenario in a second JVM through the standard debugger interface.
import com.sun.jdi.*; import com.sun.jdi.connect.*; import com.sun.jdi.event.*; import com.sun.jdi.request.*;
import java.lang.reflect.InvocationTargetException; import java.util.*; import java.util.concurrent.*;

class GapMain {
  static volatile boolean goB, doneB; static final Map<String, String> res = new ConcurrentHashMap<>();
  static void begin() {}
  static String q(Object o) { var b = new StringBuilder("\""); for (char c : String.valueOf(o).toCharArray()) { if (c == '"' || c == '\\') b.append('\\').append(c); else if (c < 32) b.append(String.format("\\u%04x", (int) c)); else b.append(c); } return b.append('"').toString(); }
  static java.lang.reflect.Method find(Class<?> c, String n) { for (var m : c.getDeclaredMethods()) if (m.getName().equals(n)) { m.setAccessible(true); return m; } return null; }
  static void act(Class<?> s, String who, Object w) {
    var m = who.equals("B") && find(s, "b") != null ? find(s, "b") : find(s, "a"); String r;
    try { if (who.equals("A")) begin(); var v = m.invoke(null, w); r = "[\"ok\"," + q(v == null ? "" : v) + "]"; }
    catch (InvocationTargetException e) { r = "[\"raised\"," + q(e.getCause()) + "]"; } catch (Exception e) { r = "[\"raised\"," + q(e) + "]"; }
    res.put(who, r);
  }
  public static void main(String[] a) throws Exception {
    var s = Class.forName("Scenario"); var w = find(s, "setup").invoke(null); var mode = a[0];
    if (mode.equals("pause")) {
      var ta = new Thread(() -> act(s, "A", w), "gap-A"); ta.start(); Thread tb = null;
      while (ta.isAlive()) { if (goB && tb == null) { tb = new Thread(() -> { act(s, "B", w); doneB = true; }, "gap-B"); tb.start(); } Thread.sleep(1); }
      if (tb != null) tb.join();
    } else for (var x : mode.split(" then ")) { var t = new Thread(() -> act(s, x, w)); t.start(); t.join(); }
    System.out.println("\nOUT {\"A\":" + res.get("A") + ",\"B\":" + res.get("B") + ",\"state\":" + q(find(s, "observe").invoke(null, w)) + "}"); System.exit(0);
  }
}

class GapDriver {
  static String code(Location l, String cp) { try { return l.sourceName() + ":" + l.lineNumber() + "  " + l.declaringType().name() + "." + l.method().name(); } catch (AbsentInformationException e) { return l.toString(); } }
  static boolean mine(Location l, String trace) { try { return !l.declaringType().name().startsWith("Gap") && (trace.isEmpty() ? !l.declaringType().name().equals("Scenario") : (l.sourcePath() + " " + l.declaringType().name().replace('.', '/')).contains(trace)); } catch (AbsentInformationException e) { return false; } }
  static String steps(List<String[]> s) { var j = new StringJoiner(",", "[", "]"); for (var x : s.subList(Math.max(0, s.size() - 60), s.size())) j.add("{\"who\":" + GapMain.q(x[0]) + ",\"kind\":" + GapMain.q(x[1]) + ",\"text\":" + GapMain.q(x[2]) + "}"); return j.toString(); }
  public static void main(String[] a) throws Exception {
    var env = System.getenv(); String mode = env.get("GAP_MODE"), trace = env.get("GAP_TRACE"); int at = Integer.parseInt(env.get("GAP_AT")); double block = Double.parseDouble(env.get("GAP_BLOCK"));
    var con = Bootstrap.virtualMachineManager().defaultConnector(); var args = con.defaultArguments();
    args.get("options").setValue("-cp \"" + a[0] + "\""); args.get("main").setValue("GapMain \"" + mode + "\"");
    var vm = con.launch(args); var out = new StringBuffer(); var p = vm.process();
    var r1 = pump(p.getInputStream(), out); var err = new StringBuffer(); var r2 = pump(p.getErrorStream(), err);
    var q = vm.eventRequestManager(); int n = 0; boolean hit = false, late = false; String where = ""; var story = new ArrayList<String[]>();
    if (mode.equals("pause")) { var cp = q.createClassPrepareRequest(); cp.addClassFilter("GapMain"); cp.enable(); }
    try { for (boolean live = true; live; ) { var set = vm.eventQueue().remove(); boolean resume = true;
      for (var e : set) {
        if (e instanceof VMDeathEvent || e instanceof VMDisconnectEvent) live = false;
        else if (e instanceof ClassPrepareEvent c) { var b = q.createBreakpointRequest(c.referenceType().methodsByName("begin").get(0).location()); b.setSuspendPolicy(EventRequest.SUSPEND_EVENT_THREAD); b.enable(); }
        else if (e instanceof BreakpointEvent b) { var s = q.createStepRequest(b.thread(), StepRequest.STEP_LINE, StepRequest.STEP_INTO); for (var x : new String[]{"java.*", "javax.*", "jdk.*", "sun.*", "com.sun.*", "GapMain*", "kotlin.*", "scala.*"}) s.addClassExclusionFilter(x); s.setSuspendPolicy(EventRequest.SUSPEND_EVENT_THREAD); s.enable(); }
        else if (e instanceof StepEvent s && mine(s.location(), trace)) {
          var spot = code(s.location(), a[0]);
          if (n++ == at) {
            hit = true; where = spot; q.deleteEventRequest(s.request()); story.add(new String[]{"tool", "pause", "Worker A is stopped before " + spot});
            var g = (ClassType) vm.classesByName("GapMain").get(0); g.setValue(g.fieldByName("goB"), vm.mirrorOf(true)); long end = System.nanoTime() + (long) (block * 1e9);
            while (!((BooleanValue) g.getValue(g.fieldByName("doneB"))).value()) { if (System.nanoTime() > end) { late = true; break; } Thread.sleep(2); }
            story.add(new String[]{"B", "end", late ? "waits for worker A" : "runs from start to end"}); story.add(new String[]{"tool", "go", "Worker A goes on"});
          } else if (!hit) story.add(new String[]{"A", "run", spot});
        }
      }
      if (live) set.resume(); } } catch (VMDisconnectedException e) { }
    r1.join(); r2.join(); var m = java.util.regex.Pattern.compile("OUT (\\{.*\\})").matcher(out); String o = null; while (m.find()) o = m.group(1);
    if (o == null) { System.err.println(err.isEmpty() ? out : err); System.exit(1); }
    story.add(new String[]{"A", "end", "finishes"});
    System.out.println("\nGAP {\"hit\":" + hit + ",\"late\":" + late + ",\"where\":" + GapMain.q(where) + ",\"steps\":" + steps(story) + ",\"outcome\":" + GapMain.q(o) + "}");
  }
  static Thread pump(java.io.InputStream in, StringBuffer to) { var t = new Thread(() -> { try (var r = new java.io.InputStreamReader(in)) { int c; while ((c = r.read()) >= 0) to.append((char) c); } catch (java.io.IOException e) { } }); t.start(); return t; }
}
