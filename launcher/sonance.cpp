#include <Python.h>
#include <climits>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <unistd.h>

namespace {
// Resolve the directory containing this executable so the launcher is
// relocatable and does not depend on a hardcoded absolute path.
std::string exe_dir() {
    char buf[PATH_MAX];
    ssize_t n = readlink("/proc/self/exe", buf, sizeof(buf) - 1);
    if (n <= 0) {
        return "";
    }
    buf[n] = '\0';
    std::string path(buf);
    size_t slash = path.find_last_of('/');
    if (slash == std::string::npos) {
        return ".";
    }
    return path.substr(0, slash);
}
}  // namespace

int main(int argc, char **argv) {
    // Preserve environment and working directory (already inherited).
    Py_Initialize();

    std::string dir = exe_dir();
    if (!dir.empty()) {
        // Make the directory that contains main.py importable so the ui,
        // audio, core and profiles packages resolve.  The launcher may live
        // in a launcher/ subdirectory while main.py lives one level up.
        std::string insert_target = dir;
        std::string candidate = dir + "/main.py";
        FILE *probe = std::fopen(candidate.c_str(), "r");
        if (!probe) {
            size_t slash = dir.find_last_of('/');
            std::string parent = (slash == std::string::npos) ? ""
                : dir.substr(0, slash);
            candidate = parent + "/main.py";
            probe = std::fopen(candidate.c_str(), "r");
            if (probe) {
                insert_target = parent;
            }
            if (probe) {
                std::fclose(probe);
            }
        } else {
            std::fclose(probe);
        }
        std::string insert = "import sys; sys.path.insert(0, \"" +
            insert_target + "\")";
        PyRun_SimpleString(insert.c_str());
    }

    // Run main.py.  Look next to the executable first, then one level up
    // (the launcher may live in a launcher/ subdirectory of the project).
    std::string script;
    if (!dir.empty()) {
        std::string next_to_exe = dir + "/main.py";
        FILE *probe = std::fopen(next_to_exe.c_str(), "r");
        if (probe) {
            std::fclose(probe);
            script = next_to_exe;
        } else {
            std::string parent = dir;
            size_t slash = parent.find_last_of('/');
            if (slash != std::string::npos) {
                parent = parent.substr(0, slash);
            }
            std::string one_up = parent + "/main.py";
            probe = std::fopen(one_up.c_str(), "r");
            if (probe) {
                std::fclose(probe);
                script = one_up;
            }
        }
    }
    if (script.empty()) {
        script = "main.py";
    }
    FILE *fp = std::fopen(script.c_str(), "r");
    if (!fp) {
        std::perror("sonance: cannot open main.py");
        Py_Finalize();
        return 1;
    }
    int rc = PyRun_SimpleFile(fp, script.c_str());
    std::fclose(fp);
    Py_Finalize();
    return rc;
}
