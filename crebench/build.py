"""Write the pilot task file from the cleaned sales table."""
from crebench import data, tasks

if __name__ == "__main__":
    t = tasks.build(data.load_clean())
    tasks.write(t, data.ROOT / "tasks" / f"pilot_{tasks.VERSION}.jsonl")
    print(f"{len(t)} tasks")
