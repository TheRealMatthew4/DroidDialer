import sys

if "--service" in sys.argv[1:]:
    from .service import main
else:
    from .app import main
sys.exit(main())
