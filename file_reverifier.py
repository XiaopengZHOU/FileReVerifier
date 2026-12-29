#!/usr/bin/python

from enum import Enum
class InputFileStyle(Enum):
    Default = 0
    Legacy = 1

# Exit codes 1 to 3 are used for command line errors.
EXIT_VERIFICATION_FAILED = 4
EXIT_UNSUPPORTED_FILE = 5
EXIT_OUTPUT_FILE_ERROR = 6

OUTPUT_FILE_NAME = "/tmp/file_reverifier.txt"

class UnsupportedFileError(Exception):
    pass

def main():
    from sys import argv
    ret, input_file_name, input_file_style, work_directory = \
        parse_command_line_options(argv)
    if 0 != ret:
        exit(ret)

    #print("InputFile: \"%s\"" % input_file_name)
    #print("WorkDirectory: \"%s\"" % work_directory)

    from sys import stderr

    # The output file is removed below: it must not be the input file.
    from os.path import exists, samefile
    if exists(OUTPUT_FILE_NAME) and samefile(input_file_name,
            OUTPUT_FILE_NAME):
        print("Error: the input file \"%s\" is also the output file. Please "
            "move it elsewhere first." % input_file_name, file=stderr)
        exit(2)

    # Remove the output file of a previous run, so that it can't be mistaken
    # for the result of this one.
    from os import remove
    try:
        remove(OUTPUT_FILE_NAME)
    except FileNotFoundError:
        pass
    except OSError as msg:
        print("Error: unable to remove the previous output file: %s" % msg,
            file=stderr)
        exit(EXIT_OUTPUT_FILE_ERROR)

    try:
        success = reverify_file(input_file_name = input_file_name,
            input_file_style = input_file_style,
            work_directory = work_directory)
    except UnsupportedFileError as msg:
        print("Error: %s. Verification aborted." % msg, file=stderr)
        exit(EXIT_UNSUPPORTED_FILE)

    if not success:
        exit(EXIT_VERIFICATION_FAILED)

def parse_command_line_options(arg_vector):
    input_file_name = None
    input_file_style = InputFileStyle.Default
    work_directory = None

    from getopt import error
    try:
        from getopt import getopt
        opts, argv = getopt(arg_vector[1:], "i:s:w:")
        for k, v in opts:
            if "-i" == k:
                from os.path import isfile
                if not isfile(v):
                    show_usage()

                    from sys import stderr
                    print("Input file not found for option \"-i '%s'\"" % v,
                        file=stderr)

                    return 2, input_file_name, input_file_style, \
                        work_directory
                else:
                    input_file_name = v
            elif "-s" == k:
                if "legacy" == v.lower():
                    input_file_style = InputFileStyle.Legacy
                elif "default" == v.lower():
                    input_file_style = InputFileStyle.Default
                else:
                    show_usage()

                    from sys import stderr
                    print("Unknown input file style \"%s\"" % v, file=stderr)

                    return 2, input_file_name, input_file_style, \
                        work_directory
            elif "-w" == k:
                from os.path import isdir
                if not isdir(v):
                    show_usage()

                    from sys import stderr
                    print("Directory not found for option \"-w '%s'\"" % v,
                        file=stderr)

                    return 2, input_file_name, input_file_style, \
                        work_directory
                else:
                    work_directory = v

    except error as msg:
        show_usage()

        from sys import stderr
        print(msg, file=stderr)

        return 1, input_file_name, input_file_style, work_directory

    if input_file_name is None:
        show_usage()

        from sys import stderr
        print("Please specifiy an input file", file=stderr)

        return 3, input_file_name, input_file_style, work_directory

    if work_directory is None:
        from os import getcwd
        work_directory = getcwd()

    return 0, input_file_name, input_file_style, work_directory

def reverify_file(input_file_name, input_file_style, work_directory):
    import sqlite3
    try:
        db = sqlite3.connect(":memory:")

        cur = db.cursor()

        statement = (
                "CREATE TABLE temp ("
                        "idx INTEGER PRIMARY KEY AUTOINCREMENT,"
                        "filename TEXT NOT NULL, "
                        "fullpath TEXT DEFAULT \"\", "
                        "checksum TEXT NOT NULL COLLATE NOCASE, "
                        "checked INTEGER DEFAULT 0, "
                        "updated INTEGER DEFAULT 0, "
                        "added INTEGER DEFAULT 0"
                    ");"
            )
        cur.execute(statement)

        if InputFileStyle.Legacy == input_file_style:
            input_file = open(input_file_name, "r", encoding="iso-8859-1")
        else:
            input_file = open(input_file_name, "r")
        lines = input_file.readlines()

        #count = 0
        for line in lines:
            line = line.strip()
            if not line:
                continue
            separator_pos = line.rfind(" ")
            target_file_name = line[:separator_pos].strip()
            target_file_checksum = line[separator_pos + 1:].strip()
            #print("Line {}: {} {}".format(count, target_file_name, \
            #    target_file_checksum))
            #count += 1

            cur.execute("INSERT INTO temp (filename, checksum) VALUES (?, ?);",
                (target_file_name, target_file_checksum))

        cur.execute("SELECT count(*) FROM temp;")
        rows = cur.fetchall()
        print("%s file(s) found in input file." % rows[0][0])

        verify_files(current_directory = work_directory, cur = cur)

        cur.execute("SELECT count(*) FROM temp WHERE checked=1;")
        rows = cur.fetchall()
        print("%s file(s) checked." % rows[0][0])

        create_new_file = False
        success = True

        cur.execute("SELECT count(*) FROM temp WHERE checked=0;")
        rows = cur.fetchall()
        print("%s file(s) unchecked." % rows[0][0])
        if (0 != rows[0][0]):
            create_new_file = True
            success = False
            cur.execute("SELECT filename, checksum FROM temp WHERE "
                "checked=0;")
            rows = cur.fetchall()
            for row in rows:
                print("Filename=\"%s\" Checksum=%s" %
                    (row[0], row[1]))

        cur.execute("SELECT count(*) FROM temp WHERE updated=1;")
        rows = cur.fetchall()
        print("%s file(s) updated." % rows[0][0])
        if (0 != rows[0][0]):
            create_new_file = True
            cur.execute("SELECT fullpath, checksum FROM temp "
                "WHERE updated=1;")
            rows = cur.fetchall()
            for row in rows:
                print("FullPath=\"%s\" Checksum=%s" %
                    (row[0], row[1]))

        cur.execute("SELECT count(*) FROM temp WHERE added=1;")
        rows = cur.fetchall()
        print("%s file(s) added." % rows[0][0])
        if (0 != rows[0][0]):
            create_new_file = True
            success = False
            cur.execute("SELECT fullpath, checksum FROM temp WHERE added=1;")
            rows = cur.fetchall()
            for row in rows:
                print("FullPath=\"%s\" Checksum=%s" %
                    (row[0], row[1]))

        # Never record a new reference when the verification has failed.
        if create_new_file and success:
            print("new file")
            with open(OUTPUT_FILE_NAME, 'w') as fh:
                cur.execute("SELECT filename, checksum FROM temp "
                    "WHERE checked=1;")
                rows = cur.fetchall()
                from os import linesep
                for row in rows:
                    fh.write(row[0] + " " + row[1] + linesep)
                    #print("filename=\"%s\" checksum=%s" % (row[0], row[1]))

        return success

    finally:
        if db:
            db.close()

def sum_from_file_CRC32(filename):
    from zlib import crc32
    with open(filename, "rb") as fh:
        hash = 0
        while True:
            s = fh.read(65536)
            if not s:
                break
            hash = crc32(s, hash)

        return "%08X" % (hash & 0xFFFFFFFF)

def show_usage():
    print("Usage: ./file_reverifier.py -i <input-file> -s <default | legacy> "
        "-w <work-dir>\n")

def verify_file(target_file_name, fullpath, checksum, cur):
    cur.execute("SELECT idx FROM temp WHERE filename=? AND checksum=? AND "
        "checked=0;", (target_file_name, checksum))
    rows = cur.fetchall()
    if rows:
        #print("idx=%s" % rows[0][0])

        cur.execute("UPDATE temp SET checked=1, fullpath=? WHERE idx=?;",
            (fullpath, rows[0][0]))

        print("\"%s\" ok" % target_file_name)
    else:
        cur.execute("SELECT idx FROM temp WHERE checksum=? AND checked=0;",
            (checksum,))
        rows = cur.fetchall()

        if rows:
            #print("idx=%s" % rows[0])

            cur.execute("UPDATE temp SET checked=1, updated=1, filename=?, "
                "fullpath=? WHERE idx=?;",
                (target_file_name, fullpath, rows[0][0]))

            print("\"%s\" updated" % target_file_name)
        else:
            cur.execute("INSERT INTO temp (filename, fullpath, checksum, "
                "added, checked) VALUES (?, ?, ?, 1, 1);",
                (target_file_name, fullpath, checksum))

            print("No match found: filename=\"%s\" checksum=%s" %
                (target_file_name, checksum))

def verify_files(current_directory, cur):
    #print(current_directory)
    from os import listdir
    items = listdir(current_directory)

    for item in items:
        from os.path import join
        fullpath = join(current_directory, item)

        #print("FullPath: \"%s\"" % fullpath)

        if item.startswith("."):
            raise UnsupportedFileError("hidden file \"%s\"" % fullpath)

        # lstat() does not follow symbolic links, unlike stat().
        from os import lstat
        st_mode = lstat(fullpath).st_mode

        from stat import S_ISDIR, S_ISLNK, S_ISREG
        if S_ISLNK(st_mode):
            raise UnsupportedFileError("symbolic link \"%s\"" % fullpath)
        elif S_ISDIR(st_mode):
            verify_files(current_directory = fullpath, cur = cur)
        elif S_ISREG(st_mode):
            #print("%s 0x%s" % (item, sum_from_file_CRC32(fullpath)))
            verify_file(target_file_name = item, fullpath = fullpath,
                 checksum = "0x" + sum_from_file_CRC32(fullpath),
                 cur = cur)
        else:
            raise UnsupportedFileError("special file \"%s\"" % fullpath)

if __name__ == "__main__":
    main()
