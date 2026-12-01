#!/usr/bin/env python3
"""Verify the six pinned questions against only the committed dev split."""
from support_prep4 import ROOT, verify_dev_source, dumps
if __name__ == '__main__':
    print(dumps(verify_dev_source(ROOT.parent)))
