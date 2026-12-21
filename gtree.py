import os
import sys
import argparse
import pyperclip
from pathspec import PathSpec
from pathspec.patterns import GitWildMatchPattern


def get_gitignore_spec(folder):
    gitignore_path = os.path.join(folder, '.gitignore')
    if os.path.exists(gitignore_path):
        with open(gitignore_path, 'r') as f:
            return PathSpec.from_lines(GitWildMatchPattern, f)
    return None


def is_os_hidden(filepath):
    if sys.platform == 'win32':
        # On Windows, "hidden" means the FILE_ATTRIBUTE_HIDDEN bit — not dotfile prefix.
        # Dotfiles are ordinary files on Windows and should be visible by default.
        try:
            import ctypes
            attrs = ctypes.windll.kernel32.GetFileAttributesW(filepath)
            return attrs != -1 and bool(attrs & 2)  # FILE_ATTRIBUTE_HIDDEN
        except Exception:
            return False
    else:
        # On Unix, dotfiles are hidden by OS convention.
        return os.path.basename(filepath).startswith('.')


def build_tree_string(dir_path, prefix="", spec=None, root_dir=None, show_all=False, mixed=False, hide_empty=False):
    root_dir = os.path.abspath(dir_path) if root_dir is None else root_dir

    def sort_key(entry):
        name, is_dir, _ = entry
        files_last = not mixed and not is_dir
        return (files_last, name.casefold(), name)

    def read_entries(dir_path, raw_items):
        entries = []
        for name in raw_items:
            if name.startswith('$'):
                continue
            full = os.path.join(dir_path, name)
            if not show_all and is_os_hidden(full):
                continue
            is_dir = os.path.isdir(full)
            if spec:
                rel = os.path.relpath(full, root_dir)
                match_path = rel + '/' if is_dir else rel
                if spec.match_file(match_path):
                    continue
            children = None
            if is_dir:
                try:
                    children = os.listdir(full)
                except PermissionError:
                    continue
                # Check before filtering so ignored or hidden items still count.
                if hide_empty and not children:
                    continue
            entries.append((name, is_dir, children))

        entries.sort(key=sort_key)
        return entries

    lines = []

    def render_folder(path, label, prefix, raw_items):
        entries = read_entries(path, raw_items)
        marker = " ..." if raw_items and not entries else ""
        lines.append(f"{label}{marker}\n")
        for i, (name, is_dir, children) in enumerate(entries):
            is_last = i == len(entries) - 1
            connector = "└── " if is_last else "├── "
            item = f"{prefix}{connector}{name}"
            if is_dir:
                child_prefix = prefix + ("    " if is_last else "│   ")
                render_folder(os.path.join(path, name), item + "/", child_prefix, children)
            else:
                lines.append(f"{item}\n")

    try:
        raw_items = os.listdir(dir_path)
    except PermissionError:
        return ""
    render_folder(dir_path, root_dir, prefix, raw_items)
    return "".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        usage="gtree.py [-ng] [-a] [-e] [-m] [-nc] [-h] [path]",
        description=(
            "A git-aware directory tree generator.\n\n"
            "With no flags, gtree hides OS-hidden files and .gitignore-excluded files.\n"
            "Folders come first by default. Names are sorted alphabetically, ignoring case.\n"
            "Empty folders are shown by default. A trailing ... means all contents were filtered out."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        add_help=False,
    )
    parser.add_argument("path", nargs="?", default=".", help="Target directory")

    visibility_group = parser.add_argument_group("File visibility options")
    visibility_group.add_argument(
        "-ng",
        "--no-gitignore",
        dest="no_gitignore",
        action="store_true",
        help="Include files ignored by .gitignore, but still hides OS-hidden files",
    )
    visibility_group.add_argument(
        "-a",
        "--all",
        dest="show_all",
        action="store_true",
        help="Include everything, including OS-hidden and .gitignore-excluded files",
    )
    visibility_group.add_argument(
        "-e",
        "--hide-empty",
        action="store_true",
        help="Hide only folders that contain no files or subfolders, even before filtering",
    )

    general_group = parser.add_argument_group("General options")
    general_group.add_argument(
        "-m",
        "--mixed",
        action="store_true",
        help="Sort folders and files together alphabetically",
    )
    general_group.add_argument(
        "-nc",
        "--no-copy",
        dest="no_copy",
        action="store_true",
        help="Do not copy output to the clipboard",
    )
    general_group.add_argument(
        "-h",
        "--help",
        action="help",
        help="Show this help message and exit",
    )

    args = parser.parse_args()

    if args.show_all or args.no_gitignore:
        gitignore_spec = None
    else:
        gitignore_spec = get_gitignore_spec(args.path)

    tree_output = build_tree_string(
        args.path,
        spec=gitignore_spec,
        show_all=args.show_all,
        mixed=args.mixed,
        hide_empty=args.hide_empty,
    )

    print(tree_output)

    if not args.no_copy and tree_output:
        pyperclip.copy(tree_output)
        print("\n[Success: Tree structure copied to clipboard]")
