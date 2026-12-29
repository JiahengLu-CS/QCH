PRAGMA foreign_keys=ON;
CREATE TABLE mm_version(
 v INTEGER PRIMARY KEY, source TEXT NOT NULL, source_key TEXT NOT NULL,
 artifact_key TEXT NOT NULL, profile TEXT NOT NULL,
 width INTEGER NOT NULL CHECK(width>0), gates INTEGER NOT NULL CHECK(gates>=0),
 depth INTEGER NOT NULL CHECK(depth>=0), twoq INTEGER NOT NULL CHECK(twoq BETWEEN 0 AND gates),
 UNIQUE(source,source_key,artifact_key,profile)
) STRICT;
CREATE INDEX mm_budget ON mm_version(profile,width,depth,twoq);
CREATE TABLE mm_node(
 v INTEGER NOT NULL REFERENCES mm_version ON DELETE CASCADE,
 id INTEGER NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('IN','G','OUT')),
 wire INTEGER, op TEXT, arity INTEGER NOT NULL, params TEXT NOT NULL DEFAULT '[]',
 PRIMARY KEY(v,id), UNIQUE(v,kind,wire),
 CHECK((kind='G' AND wire IS NULL AND op IS NOT NULL AND arity>0) OR
       (kind<>'G' AND wire IS NOT NULL AND wire>=0 AND op IS NULL AND arity=1))
) STRICT, WITHOUT ROWID;
CREATE INDEX mm_by_op ON mm_node(op,v,id) WHERE kind='G';
CREATE TABLE mm_edge(
 v INTEGER NOT NULL, src INTEGER NOT NULL, sp INTEGER NOT NULL CHECK(sp>=0),
 dst INTEGER NOT NULL, dp INTEGER NOT NULL CHECK(dp>=0), q INTEGER NOT NULL CHECK(q>=0),
 PRIMARY KEY(v,src,sp), UNIQUE(v,dst,dp), CHECK(src<dst),
 FOREIGN KEY(v,src) REFERENCES mm_node(v,id) ON DELETE CASCADE,
 FOREIGN KEY(v,dst) REFERENCES mm_node(v,id) ON DELETE CASCADE
) STRICT, WITHOUT ROWID;
CREATE VIEW mm_gate AS
 SELECT n.v,n.id AS gate_index,n.op,n.params,e.dp AS operand,e.q
 FROM mm_node n JOIN mm_edge e ON n.v=e.v AND n.id=e.dst WHERE n.kind='G';
CREATE TABLE mm_source(v INTEGER PRIMARY KEY REFERENCES mm_version ON DELETE CASCADE, name TEXT NOT NULL, qasm TEXT NOT NULL) STRICT;
CREATE INDEX mm_name ON mm_source(name);
