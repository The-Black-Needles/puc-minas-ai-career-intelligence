-- 042 • PostgreSQL 16. A origem é função da série, portanto (s,k) identifica K.
CREATE SCHEMA bronze;
CREATE SCHEMA gold;

CREATE TABLE serie (
    s text PRIMARY KEY,
    source text NOT NULL,
    normalizer text NOT NULL DEFAULT 'N1' CHECK(normalizer='N1'),
    applied bigint NOT NULL DEFAULT 0,
    complete bigint NOT NULL DEFAULT 0,
    seq bigint NOT NULL DEFAULT 0,
    CHECK(complete>=0 AND applied BETWEEN complete AND complete+1 AND seq BETWEEN 0 AND applied)
);
CREATE TABLE plano (
    s text REFERENCES serie,
    step bigint CHECK(step>0),
    parent bigint NOT NULL CHECK(parent=step-1),
    seq bigint NOT NULL CHECK(seq>0),
    kind text NOT NULL CHECK(kind IN ('DADOS','CONFIG')),
    captured_at timestamptz NOT NULL,
    digest text NOT NULL,
    capture_hash text NOT NULL,
    body jsonb NOT NULL,
    PRIMARY KEY(s,step),
    UNIQUE(s,step,kind,seq)
);
CREATE TABLE perfil (
    s text REFERENCES serie, p text, v bigint CHECK(v>0),
    body jsonb NOT NULL, digest text NOT NULL, fact_hash text NOT NULL,
    origin text NOT NULL DEFAULT 'SYNTHETIC' CHECK(origin='SYNTHETIC'),
    PRIMARY KEY(s,p,v)
);
CREATE TABLE especificacao (
    s text REFERENCES serie, family text CHECK(family IN ('G','E','X','U')), version text,
    body jsonb NOT NULL, digest text NOT NULL,
    PRIMARY KEY(s,family,version)
);
CREATE TABLE plano_perfil (
    s text, step bigint, p text, v bigint NOT NULL,
    PRIMARY KEY(s,step,p),
    UNIQUE(s,step,p,v),
    FOREIGN KEY(s,step) REFERENCES plano,
    FOREIGN KEY(s,p,v) REFERENCES perfil
);

-- A mesma relação também conserva rejeições, sem atribuir um plano válido a elas.
CREATE TABLE execucao (
    run uuid PRIMARY KEY,
    s text NOT NULL, step bigint NOT NULL, accepted_step bigint,
    requested text NOT NULL,
    started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    finished_at timestamptz,
    status text NOT NULL, reason text, generation bigint,
    context jsonb NOT NULL,
    expected bigint NOT NULL DEFAULT 0,
    snapshot bigint, applied bigint, complete bigint,
    CHECK(accepted_step IS NULL OR accepted_step=step),
    UNIQUE(s,accepted_step,run),
    FOREIGN KEY(s,accepted_step) REFERENCES plano,
    FOREIGN KEY(s,snapshot) REFERENCES plano
);
CREATE TABLE bronze.objeto (
    sha256 text PRIMARY KEY,
    payload bytea NOT NULL,
    size_bytes bigint GENERATED ALWAYS AS (octet_length(payload)) STORED,
    format text NOT NULL DEFAULT 'CSV',
    CHECK(sha256=encode(sha256(payload),'hex'))
);
CREATE TABLE bronze.parte (
    run uuid REFERENCES execucao, part text, attempt bigint CHECK(attempt>0),
    received_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    source text NOT NULL, captured_at timestamptz NOT NULL, expected text,
    sha256 text REFERENCES bronze.objeto, state text NOT NULL,
    meta jsonb NOT NULL,
    PRIMARY KEY(run,part,attempt),
    CHECK(state IN ('OK','INVALID','UNAVAILABLE')),
    CHECK(state<>'OK' OR (sha256 IS NOT NULL AND expected IS NOT NULL AND sha256=expected)),
    CHECK(state<>'UNAVAILABLE' OR sha256 IS NULL)
);
CREATE VIEW bronze.efetiva AS
    SELECT DISTINCT ON (run,part) * FROM bronze.parte ORDER BY run,part,attempt DESC;

CREATE TABLE aplicacao (
    s text, step bigint, kind text NOT NULL, seq bigint NOT NULL,
    creator uuid NOT NULL, owner uuid, generation bigint NOT NULL CHECK(generation>0),
    expires_at timestamptz, finalizer uuid, effects jsonb NOT NULL,
    PRIMARY KEY(s,step),
    UNIQUE(s,step,seq,creator),
    FOREIGN KEY(s,step,kind,seq) REFERENCES plano(s,step,kind,seq),
    FOREIGN KEY(s,step,creator) REFERENCES execucao(s,accepted_step,run),
    FOREIGN KEY(s,step,owner) REFERENCES execucao(s,accepted_step,run),
    FOREIGN KEY(s,step,finalizer) REFERENCES execucao(s,accepted_step,run),
    CHECK((owner IS NULL)=(expires_at IS NULL)),
    CHECK(finalizer IS NULL OR owner IS NULL)
);
CREATE UNIQUE INDEX uma_captura ON aplicacao(s,seq) WHERE kind='DADOS';
CREATE UNIQUE INDEX uma_pendente ON aplicacao(s) WHERE finalizer IS NULL;

CREATE TABLE oportunidade (
    s text REFERENCES serie, k text, n bigint NOT NULL, last_seen_seq bigint NOT NULL,
    PRIMARY KEY(s,k)
);
CREATE TABLE revisao (
    s text, k text, n bigint CHECK(n>0),
    first_seq bigint NOT NULL, step bigint NOT NULL,
    previous bigint, fingerprint text NOT NULL,
    material jsonb NOT NULL, change text NOT NULL CHECK(change IN ('INCLUSAO','MUDANCA','RETORNO')),
    PRIMARY KEY(s,k,n),
    UNIQUE(s,k,first_seq),
    CHECK((n=1 AND previous IS NULL) OR (n>1 AND previous IS NOT NULL AND previous=n-1)),
    FOREIGN KEY(s,k) REFERENCES oportunidade DEFERRABLE INITIALLY DEFERRED,
    FOREIGN KEY(s,k,previous) REFERENCES revisao,
    FOREIGN KEY(s,step) REFERENCES aplicacao
);
CREATE TABLE observacao (
    s text, k text, seq bigint, n bigint NOT NULL,
    step bigint NOT NULL, run uuid NOT NULL,
    part text NOT NULL, attempt bigint NOT NULL, line bigint NOT NULL CHECK(line>0),
    url text NOT NULL, line_hash text NOT NULL,
    data jsonb NOT NULL,
    change text NOT NULL CHECK(change IN ('INCLUSAO','MUDANCA','RETORNO','IGUAL')),
    PRIMARY KEY(s,k,seq),
    UNIQUE(s,k,seq,n),
    UNIQUE(run,part,line),
    FOREIGN KEY(s,k,n) REFERENCES revisao,
    FOREIGN KEY(s,step,seq,run) REFERENCES aplicacao(s,step,seq,creator),
    FOREIGN KEY(run,part,attempt) REFERENCES bronze.parte
);
ALTER TABLE oportunidade ADD FOREIGN KEY(s,k,last_seen_seq,n) REFERENCES observacao(s,k,seq,n);

CREATE TABLE gold.avaliacao (
    s text, k text, n bigint, p text, v bigint, g text, e text, x text, u text,
    result jsonb NOT NULL, digest text NOT NULL,
    producer uuid NOT NULL, step bigint NOT NULL,
    PRIMARY KEY(s,k,n,p,v,g,e,x,u),
    FOREIGN KEY(s,k,n) REFERENCES revisao,
    FOREIGN KEY(s,p,v) REFERENCES perfil,
    FOREIGN KEY(s,step,producer) REFERENCES execucao(s,accepted_step,run)
);
CREATE TABLE alvo (
    s text, step bigint, k text, n bigint, p text, v bigint, g text, e text, x text, u text,
    state text NOT NULL CHECK(state IN ('PENDENTE','FEITO','REUSADO')),
    eval_n bigint,
    PRIMARY KEY(s,step,k,n,p,v,g,e,x,u),
    FOREIGN KEY(s,step) REFERENCES aplicacao,
    FOREIGN KEY(s,step,p,v) REFERENCES plano_perfil(s,step,p,v),
    FOREIGN KEY(s,k,n) REFERENCES revisao,
    CHECK((state='PENDENTE')=(eval_n IS NULL) AND (eval_n IS NULL OR eval_n=n)),
    FOREIGN KEY(s,k,eval_n,p,v,g,e,x,u) REFERENCES gold.avaliacao
);
CREATE TABLE gold.relatorio (
    s text, step bigint, scope text,
    body jsonb NOT NULL, digest text NOT NULL, presentation text NOT NULL DEFAULT 'R1',
    finalizer uuid NOT NULL,
    PRIMARY KEY(s,step,scope),
    FOREIGN KEY(s,step) REFERENCES aplicacao,
    FOREIGN KEY(s,step,finalizer) REFERENCES execucao(s,accepted_step,run)
);

-- D é recomputável em qualquer corte sem usar o catálogo corrente.
CREATE VIEW ultima_observacao AS
    SELECT DISTINCT ON (a.s,a.step,o.k) a.s,a.step,a.seq AS cut_seq,o.k,o.n,o.seq,
           o.run,o.part,o.attempt,o.line,o.url,o.line_hash,o.data,b.sha256,b.captured_at
    FROM aplicacao a JOIN observacao o ON o.s=a.s AND o.seq<=a.seq
    JOIN bronze.parte b USING(run,part,attempt)
    ORDER BY a.s,a.step,o.k,o.seq DESC;
CREATE VIEW desejado AS
    SELECT o.s,o.step,o.k,o.n,f.p,f.v,
           d.body->>'G' AS g,d.body->>'E' AS e,d.body->>'X' AS x,d.body->>'U' AS u
    FROM ultima_observacao o JOIN plano d USING(s,step) JOIN plano_perfil f USING(s,step);

CREATE FUNCTION imutavel() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Registro imutável em %', TG_TABLE_NAME;
END $$;
DO $$
DECLARE rel regclass;
BEGIN
    FOREACH rel IN ARRAY ARRAY['plano','perfil','plano_perfil','especificacao','bronze.objeto',
        'bronze.parte','observacao','revisao','gold.avaliacao','gold.relatorio']::regclass[]
    LOOP
        EXECUTE format('CREATE TRIGGER preservar BEFORE UPDATE OR DELETE ON %s FOR EACH ROW EXECUTE FUNCTION imutavel()',rel);
    END LOOP;
END $$;
