"""Console entry point for the one-file bridge."""

from multiprocessing import freeze_support

if __name__ == "__main__":
    freeze_support()
    from bci_tcm_rehab.bridge.server import main

    main()
