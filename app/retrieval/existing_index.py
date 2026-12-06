"""Read metadata and stage disposable copies of the saved Chroma index."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import UUID

INDEX_FILES = {
    "data_level0.bin",
    "header.bin",
    "index_metadata.pickle",
    "length.bin",
    "link_lists.bin",
}


def index_files(directory: Path) -> list[Path]:
    database = directory / "chroma.sqlite3"
    if not database.is_file():
        raise FileNotFoundError(database)
    sidecars = ("-wal", "-shm", "-journal")
    if any(database.with_name(database.name + suffix).exists() for suffix in sidecars):
        raise RuntimeError("Chroma has SQLite sidecars; close other users of the index")
    segments = [
        path
        for path in directory.glob("*/*")
        if path.name in INDEX_FILES and path.is_file()
    ]
    return [database, *segments]


def collection_metadata(directory: Path, collection: str) -> dict:
    database = directory / "chroma.sqlite3"
    uri = database.resolve().as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as connection:
        row = connection.execute(
            """
            SELECT collections.dimension, collections.schema_str, segments.id
            FROM collections
            JOIN segments ON segments.collection = collections.id
            WHERE collections.name = ? AND segments.scope = 'VECTOR'
            """,
            (collection,),
        ).fetchone()
    if row is None:
        raise ValueError(f"Missing saved Chroma collection {collection!r}")
    dimension, schema_json, segment_id = row
    segment = directory / str(UUID(segment_id))
    if any(not (segment / filename).is_file() for filename in INDEX_FILES):
        raise ValueError(f"Saved Chroma segment {segment_id} is incomplete")

    schema = json.loads(schema_json or "{}")
    embedding = schema.get("keys", {}).get("#embedding", {})
    vector_index = embedding.get("float_list", {}).get("vector_index", {})
    configuration = vector_index.get("config", {})
    hnsw_fields = ("ef_search", "ef_construction", "max_neighbors")
    hnsw = configuration.get("hnsw", {})
    return {
        "collection_name": collection,
        "dimension": dimension,
        "vector_segment": segment_id,
        "distance_space": configuration.get("space"),
        "hnsw": {key: hnsw[key] for key in hnsw_fields if key in hnsw},
    }
