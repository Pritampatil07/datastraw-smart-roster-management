"""Load the sample Northwind Commerce Ops workspace."""

from app.database import SessionLocal
from app.services.seed import reset_demo_data


def main() -> None:
    db = SessionLocal()
    try:
        result = reset_demo_data(db)
    finally:
        db.close()
    print(result)


if __name__ == "__main__":
    main()
