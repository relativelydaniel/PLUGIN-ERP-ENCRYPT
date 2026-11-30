import os
import sys

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

from django.core.management import call_command


if __name__ == "__main__":
    call_command("cli", *sys.argv[1:])
