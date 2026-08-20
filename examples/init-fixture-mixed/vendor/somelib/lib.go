package somelib

// Deliberately committed vendored dependency — this file must survive the
// first commit; init_git.py must never auto-ignore vendor/.
func Hello() string { return "hello" }
