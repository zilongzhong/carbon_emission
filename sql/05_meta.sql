CREATE TABLE IF NOT EXISTS meta.datasets (
    dataset    text PRIMARY KEY,
    file_name  text NOT NULL,
    source     text NOT NULL,
    terms      text NOT NULL,
    sha256     text NOT NULL,
    n_rows     integer NOT NULL,
    loaded_at  timestamptz NOT NULL DEFAULT now()
);
