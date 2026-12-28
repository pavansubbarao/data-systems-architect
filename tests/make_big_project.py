"""Writes a made-up project of 210 modules in seven languages, with planted faults and safe look-alikes.

    python tests/make_big_project.py FOLDER ANSWERS.json
"""
import os,random,json,sys,shutil
random.seed(7); R=sys.argv[1]; truth={}; safe=set()
def w(p,t): p=f"{R}/{p}"; os.makedirs(os.path.dirname(p),exist_ok=True); open(p,"w").write(t)
def cap(s): return "".join(x.title() for x in s.split("_"))
def java(m,t,kind):
    E=cap(t); w(f"{m}/pom.xml","<project/>"); d=f"{m}/src/main/java/x/{t}"
    w(f"{d}/{E}.java",f'package x.{t};\n@Entity @Table(name="{t}")\npublic class {E} {{ int id; int amount; int getAmount(){{return amount;}} void setAmount(int a){{amount=a;}} }}')
    q={"cond":f'@Modifying @Query("update {E} e set e.amount = e.amount - :n where e.id = :id and e.amount >= :n")\n int take(int id,int n);',"lock":f'@Lock(LockModeType.PESSIMISTIC_WRITE) @Query("select e from {E} e where e.id=:id")\n {E} findLocked(int id);'}.get(kind,"")
    w(f"{d}/{E}Repository.java",f'package x.{t};\npublic interface {E}Repository extends JpaRepository<{E}, Integer> {{ {q} }}')
    body={"race":f"{E} e = {t}Repository.findById(id).get();\n if (e.getAmount() < n) throw new RuntimeException();\n e.setAmount(e.getAmount()-n);\n {t}Repository.save(e);","cond":f"if ({t}Repository.take(id,n)==0) throw new RuntimeException();","lock":f"{E} e = {t}Repository.findLocked(id);\n if (e.getAmount() < n) throw new RuntimeException();\n e.setAmount(e.getAmount()-n);\n {t}Repository.save(e);","dual":f"{t}Repository.save(new {E}());\n kafkaTemplate.send(\"{t}\", \"x\");"}[kind]
    w(f"{d}/{E}Service.java",f"package x.{t};\n@Service public class {E}Service {{\n private final {E}Repository {t}Repository; private KafkaTemplate<String,String> kafkaTemplate;\n @Transactional\n public void take{E}(int id,int n) {{\n {body}\n }} }}")
    w(f"{d}/{E}Controller.java",f'package x.{t};\n@RestController @RequestMapping("/{t}") public class {E}Controller {{\n private final {E}Service {t}Service;\n @PostMapping("/take") public void post(int id,int n) {{ {t}Service.take{E}(id,n); }} }}')
    return f"take{E}"
def py(m,t,kind):
    E=cap(t); w(f"{m}/pyproject.toml","[project]\nname='x'")
    b={"race":f'    row = conn.execute("SELECT amount FROM {t} WHERE id = %s", (id,)).fetchone()\n    if row[0] < n:\n        raise ValueError\n    conn.execute("UPDATE {t} SET amount = %s WHERE id = %s", (row[0]-n, id))',"cond":f'    c = conn.execute("UPDATE {t} SET amount = amount - %s WHERE id = %s AND amount >= %s", (n, id, n))\n    if c.rowcount == 0:\n        raise ValueError',"lock":f'    row = conn.execute("SELECT amount FROM {t} WHERE id = %s FOR UPDATE", (id,)).fetchone()\n    if row[0] < n:\n        raise ValueError\n    conn.execute("UPDATE {t} SET amount = %s WHERE id = %s", (row[0]-n, id))',"dual":f'    conn.execute("INSERT INTO {t} (id) VALUES (%s)", (id,))\n    producer.publish("{t}", id)'}[kind]
    w(f"{m}/{t}_svc/logic.py",f"def take_{t}(conn, producer, id, n):\n{b}\n"); w(f"{m}/{t}_svc/api.py",f'from .logic import take_{t}\n@app.post("/{t}")\ndef post_{t}(id: int, n: int):\n    return take_{t}(conn, producer, id, n)\n'); return f"take_{t}"
def ts(m,t,kind):
    E=cap(t); w(f"{m}/package.json","{}"); c=E[0].lower()+E[1:]
    b={"race":f"const row = await prisma.{c}.findUnique({{ where: {{ id }} }});\n  if (row.amount < n) throw new Error('no');\n  await prisma.{c}.update({{ where: {{ id }}, data: {{ amount: row.amount - n }} }});","cond":f"const r = await db.query(`UPDATE {t} SET amount = amount - $1 WHERE id = $2 AND amount >= $1`, [n, id]);\n  if (!r.rowCount) throw new Error('no');","lock":f"await db.tx(async (tx) => {{ const r = await tx.query('SELECT amount FROM {t} WHERE id=$1 FOR UPDATE', [id]); if (r.rows[0].amount < n) throw new Error('no'); await tx.query('UPDATE {t} SET amount=$1 WHERE id=$2', [r.rows[0].amount - n, id]); }});","dual":f"await db.query('INSERT INTO {t} (id) VALUES ($1)', [id]);\n  await queue.publish('{t}', id);"}[kind]
    w(f"{m}/src/logic.ts",f"export async function take{E}(id: number, n: number): Promise<void> {{\n  {b}\n}}\n"); w(f"{m}/src/routes.ts",f"import {{ take{E} }} from './logic';\nrouter.post('/{t}', async (req, res) => {{ await take{E}(req.body.id, req.body.n); res.end(); }});\n"); return f"take{E}"
def go(m,t,kind):
    E=cap(t); w(f"{m}/go.mod",f"module x/{t}\n")
    b={"race":f'var a int\n db.QueryRowContext(ctx, "SELECT amount FROM {t} WHERE id = $1", id).Scan(&a)\n if a < n {{ return errNo }}\n _, err := db.ExecContext(ctx, "UPDATE {t} SET amount = $1 WHERE id = $2", a-n, id)\n return err',"cond":f'r, err := db.ExecContext(ctx, `UPDATE {t} SET amount = amount - $1 WHERE id = $2 AND amount >= $1`, n, id)\n if c, _ := r.RowsAffected(); c == 0 {{ return errNo }}\n return err',"lock":f'var a int\n tx.QueryRowContext(ctx, "SELECT amount FROM {t} WHERE id = $1 FOR UPDATE", id).Scan(&a)\n if a < n {{ return errNo }}\n _, err := tx.ExecContext(ctx, "UPDATE {t} SET amount = $1 WHERE id = $2", a-n, id)\n return err',"dual":f'db.ExecContext(ctx, "INSERT INTO {t} (id) VALUES ($1)", id)\n return producer.Publish("{t}", id)'}[kind]
    w(f"{m}/logic.go",f"package {t}\nfunc Take{E}(ctx context.Context, id int, n int) error {{\n {b}\n}}\n"); w(f"{m}/api.go",f'package {t}\nfunc routes(mux *http.ServeMux) {{ mux.HandleFunc("/{t}", handle{E}) }}\nfunc handle{E}(w http.ResponseWriter, r *http.Request) {{ Take{E}(r.Context(), 1, 2) }}\n'); return f"Take{E}"
def rb(m,t,kind):
    E=cap(t); w(f"{m}/{t}.gemspec","")
    b={"race":f"row = {E}.find(id)\n    raise 'no' if row.amount < n\n    row.amount -= n\n    row.save!","cond":f"raise 'no' if {E}.where(id: id).where('amount >= ?', n).update_all(['amount = amount - ?', n]) == 0","lock":f"{E}.transaction do\n      row = {E}.lock(true).find(id)\n      raise 'no' if row.amount < n\n      row.update!(amount: row.amount - n)\n    end","dual":f"{E}.create!(id: id)\n    {E}Job.perform_later(id)"}[kind]
    w(f"{m}/app/models/{t}.rb",f"class {E} < ApplicationRecord\n  self.table_name = '{t}'\nend\n"); w(f"{m}/app/services/{t}_taker.rb",f"class {E}Taker\n  def take_{t}(id, n)\n    {b}\n  end\nend\n"); w(f"{m}/app/controllers/{t}_controller.rb",f"class {E}Controller\n  def create\n    {E}Taker.new.take_{t}(params[:id], params[:n])\n  end\nend\n"); return f"take_{t}"
def cs(m,t,kind):
    E=cap(t); w(f"{m}/{E}.csproj","<Project/>")
    b={"race":f'var a = await _db.ExecuteScalarAsync<int>("SELECT amount FROM {t} WHERE id=@id", new {{ id }});\n if (a < n) throw new Exception();\n await _db.ExecuteAsync("UPDATE {t} SET amount=@v WHERE id=@id", new {{ v = a-n, id }});',"cond":f'var c = await _db.ExecuteAsync("UPDATE {t} SET amount = amount - @n WHERE id=@id AND amount >= @n", new {{ n, id }});\n if (c == 0) throw new Exception();',"lock":f'var a = await _db.ExecuteScalarAsync<int>("SELECT amount FROM {t} WITH (UPDLOCK) WHERE id=@id", new {{ id }});\n if (a < n) throw new Exception();\n await _db.ExecuteAsync("UPDATE {t} SET amount=@v WHERE id=@id", new {{ v = a-n, id }});',"dual":f'await _db.ExecuteAsync("INSERT INTO {t} (id) VALUES (@id)", new {{ id }});\n await _serviceBus.SendMessageAsync("{t}");'}[kind]
    w(f"{m}/{E}Service.cs",f"public class {E}Service {{\n public async Task Take{E}(int id, int n) {{\n {b}\n }} }}"); w(f"{m}/{E}Controller.cs",f'public class {E}Controller : Controller {{\n private readonly {E}Service _{t}Service;\n [HttpPost("{t}")] public async Task Post(int id, int n) {{ await _{t}Service.Take{E}(id, n); }} }}'); return f"Take{E}"
def php(m,t,kind):
    E=cap(t); w(f"{m}/composer.json","{}")
    b={"race":f'$row = $this->db->query("SELECT amount FROM {t} WHERE id = ?", [$id]);\n if ($row->amount < $n) {{ throw new \\Exception(); }}\n $this->db->execute("UPDATE {t} SET amount = ? WHERE id = ?", [$row->amount - $n, $id]);',"cond":f'$c = $this->db->execute("UPDATE {t} SET amount = amount - ? WHERE id = ? AND amount >= ?", [$n, $id, $n]);\n if ($c == 0) {{ throw new \\Exception(); }}',"lock":f'$row = $this->db->query("SELECT amount FROM {t} WHERE id = ? FOR UPDATE", [$id]);\n if ($row->amount < $n) {{ throw new \\Exception(); }}\n $this->db->execute("UPDATE {t} SET amount = ? WHERE id = ?", [$row->amount - $n, $id]);',"dual":f'$this->db->execute("INSERT INTO {t} (id) VALUES (?)", [$id]);\n $this->queue->publish("{t}", $id);'}[kind]
    w(f"{m}/src/{E}Service.php",f"<?php\nclass {E}Service {{\n public function take{E}($id, $n) {{\n {b}\n }} }}"); w(f"{m}/routes.php",f"<?php\nRoute::post('/{t}', function ($r) {{ (new {E}Service())->take{E}($r->id, $r->n); }});"); return f"take{E}"
gens=[java,py,ts,go,rb,cs,php]; N=210
for i in range(N):
    t=f"{random.choice(['bin','shelf','crate','tray','rack','pallet'])}_{i:03d}x"; k=random.choices(["race","dual","cond","lock"],[35,20,25,20])[0]; g=gens[i%7]; m=f"{random.choice(['core','billing','ops','edge'])}/m{i:03d}_{g.__name__}"; f=g(m,t,k); truth[t]=(k,g.__name__,f)
json.dump(truth,open(sys.argv[2],"w")); print(N,"modules")
