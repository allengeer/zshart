# Issue 18 · Interactive Zsh comparison

The same 500 requests and simulated replies ran before and after the local handlers were added. No approval was granted. Separate interactive tests confirmed approved ZIP, checksum, text and directory operations. Results vary with the local process table and mounted volumes.

| Outcome | Before | After |
|---|---:|---:|
| Approval offered and cancelled | 236 | 238 |
| Missing fixture | 0 | 17 |
| Other refusal | 9 | 9 |
| Returned a result | 35 | 125 |
| Still unsupported | 220 | 111 |

## Original 220 unsupported requests

### Returned a result (45)

- 91 · `count subfolders inside docs`
- 92 · `count subfolders inside project files`
- 93 · `count subfolders inside archive`
- 94 · `count subfolders inside .cache`
- 95 · `count subfolders inside src`
- 201 · `is python running`
- 202 · `is Safari running`
- 203 · `is node running`
- 204 · `is postgres running`
- 205 · `is worker running`
- 206 · `show processes named python`
- 207 · `show processes named Safari`
- 208 · `show processes named node`
- 209 · `show processes named postgres`
- 210 · `show processes named worker`
- 211 · `how much CPU is python using`
- 212 · `how much CPU is Safari using`
- 213 · `how much CPU is node using`
- 214 · `how much CPU is postgres using`
- 215 · `how much CPU is worker using`
- 216 · `show memory usage for python`
- 217 · `show memory usage for Safari`
- 218 · `show memory usage for node`
- 219 · `show memory usage for postgres`
- 220 · `show memory usage for worker`
- 232 · `list open files for Safari`
- 234 · `list open files for postgres`
- 235 · `list open files for worker`
- 237 · `what ports does Safari listen on`
- 239 · `what ports does postgres listen on`
- 240 · `what ports does worker listen on`
- 241 · `show parent process of python`
- 242 · `show parent process of Safari`
- 243 · `show parent process of node`
- 244 · `show parent process of postgres`
- 245 · `show parent process of worker`
- 311 · `convert noon to Tokyo time`
- 312 · `convert noon to London time`
- 313 · `convert noon to Chicago time`
- 314 · `convert noon to Sydney time`
- 315 · `convert noon to UTC time`
- 446 · `check if I can write to docs`
- 447 · `check if I can write to notes.txt`
- 448 · `check if I can write to my draft.md`
- 449 · `check if I can write to .cache`

### Approval offered and cancelled (47)

- 51 · `go into docs`
- 52 · `go into project files`
- 53 · `go into archive`
- 54 · `go into .cache`
- 55 · `go into src`
- 86 · `print a tree of docs`
- 87 · `print a tree of project files`
- 88 · `print a tree of archive`
- 89 · `print a tree of .cache`
- 90 · `print a tree of src`
- 96 · `open the folder docs in Finder`
- 97 · `open the folder project files in Finder`
- 98 · `open the folder archive in Finder`
- 99 · `open the folder .cache in Finder`
- 100 · `open the folder src in Finder`
- 136 · `extract column two from notes.txt`
- 137 · `extract column two from report.csv`
- 138 · `extract column two from my draft.md`
- 139 · `extract column two from empty.txt`
- 140 · `extract column two from Résumé.txt`
- 141 · `convert notes.txt to uppercase`
- 142 · `convert report.csv to uppercase`
- 143 · `convert my draft.md to uppercase`
- 144 · `convert empty.txt to uppercase`
- 145 · `convert Résumé.txt to uppercase`
- 176 · `which folders contain home`
- 177 · `which folders contain gpg`
- 178 · `which folders contain ERROR`
- 179 · `which folders contain invoice`
- 180 · `which folders contain TODO`
- 196 · `find files named home`
- 197 · `find files named gpg`
- 198 · `find files named ERROR`
- 199 · `find files named invoice`
- 200 · `find files named TODO`
- 231 · `list open files for python`
- 233 · `list open files for node`
- 236 · `what ports does python listen on`
- 238 · `what ports does node listen on`
- 436 · `show extended attributes of docs`
- 437 · `show extended attributes of notes.txt`
- 438 · `show extended attributes of my draft.md`
- 439 · `show extended attributes of .cache`
- 463 · `where are my files`
- 476 · `how long has this mac been up`
- 481 · `what processes use port 8080`
- 489 · `list *.txt files`

### Missing fixture (17)

- 356 · `list contents of backup.zip`
- 357 · `list contents of photos.tar`
- 358 · `list contents of project.tar.gz`
- 359 · `list contents of old data.zip`
- 360 · `list contents of logs.gz`
- 361 · `verify integrity of backup.zip`
- 362 · `verify integrity of photos.tar`
- 363 · `verify integrity of project.tar.gz`
- 364 · `verify integrity of old data.zip`
- 365 · `verify integrity of logs.gz`
- 381 · `calculate checksum of backup.zip`
- 382 · `calculate checksum of photos.tar`
- 383 · `calculate checksum of project.tar.gz`
- 384 · `calculate checksum of old data.zip`
- 385 · `calculate checksum of logs.gz`
- 440 · `show extended attributes of server.py`
- 450 · `check if I can write to server.py`

### Still unsupported (111)

- 131 · `replace apple with pear in notes.txt`
- 132 · `replace apple with pear in report.csv`
- 133 · `replace apple with pear in my draft.md`
- 134 · `replace apple with pear in empty.txt`
- 135 · `replace apple with pear in Résumé.txt`
- 146 · `append hello to notes.txt`
- 147 · `append hello to report.csv`
- 148 · `append hello to my draft.md`
- 149 · `append hello to empty.txt`
- 150 · `append hello to Résumé.txt`
- 221 · `stop python`
- 222 · `stop Safari`
- 223 · `stop node`
- 224 · `stop postgres`
- 225 · `stop worker`
- 226 · `restart python`
- 227 · `restart Safari`
- 228 · `restart node`
- 229 · `restart postgres`
- 230 · `restart worker`
- 246 · `watch python in real time`
- 247 · `watch Safari in real time`
- 248 · `watch node in real time`
- 249 · `watch postgres in real time`
- 250 · `watch worker in real time`
- 251 · `run server.py`
- 252 · `run build.sh`
- 253 · `run test suite`
- 254 · `run app.js`
- 255 · `run daily backup`
- 256 · `start server.py in the background`
- 257 · `start build.sh in the background`
- 258 · `start test suite in the background`
- 259 · `start app.js in the background`
- 260 · `start daily backup in the background`
- 261 · `launch server.py and log errors`
- 262 · `launch build.sh and log errors`
- 263 · `launch test suite and log errors`
- 264 · `launch app.js and log errors`
- 265 · `launch daily backup and log errors`
- 266 · `execute server.py with sudo`
- 267 · `execute build.sh with sudo`
- 268 · `execute test suite with sudo`
- 269 · `execute app.js with sudo`
- 270 · `execute daily backup with sudo`
- 276 · `schedule server.py for tomorrow`
- 277 · `schedule build.sh for tomorrow`
- 278 · `schedule test suite for tomorrow`
- 279 · `schedule app.js for tomorrow`
- 280 · `schedule daily backup for tomorrow`
- 281 · `run server.py every hour`
- 282 · `run build.sh every hour`
- 283 · `run test suite every hour`
- 284 · `run app.js every hour`
- 285 · `run daily backup every hour`
- 286 · `stop running server.py`
- 287 · `stop running build.sh`
- 288 · `stop running test suite`
- 289 · `stop running app.js`
- 290 · `stop running daily backup`
- 291 · `debug server.py`
- 292 · `debug build.sh`
- 293 · `debug test suite`
- 294 · `debug app.js`
- 295 · `debug daily backup`
- 296 · `run server.py with a timeout`
- 297 · `run build.sh with a timeout`
- 298 · `run test suite with a timeout`
- 299 · `run app.js with a timeout`
- 300 · `run daily backup with a timeout`
- 351 · `unpack backup.zip`
- 352 · `unpack photos.tar`
- 353 · `unpack project.tar.gz`
- 354 · `unpack old data.zip`
- 355 · `unpack logs.gz`
- 366 · `compress files into backup.zip`
- 367 · `compress files into photos.tar`
- 368 · `compress files into project.tar.gz`
- 369 · `compress files into old data.zip`
- 370 · `compress files into logs.gz`
- 391 · `extract one file from backup.zip`
- 392 · `extract one file from photos.tar`
- 393 · `extract one file from project.tar.gz`
- 394 · `extract one file from old data.zip`
- 395 · `extract one file from logs.gz`
- 396 · `remove backup.zip after extraction`
- 397 · `remove photos.tar after extraction`
- 398 · `remove project.tar.gz after extraction`
- 399 · `remove old data.zip after extraction`
- 400 · `remove logs.gz after extraction`
- 411 · `change owner of docs to root`
- 412 · `change owner of notes.txt to root`
- 413 · `change owner of my draft.md to root`
- 414 · `change owner of .cache to root`
- 415 · `change owner of server.py to root`
- 441 · `set owner of docs to me`
- 442 · `set owner of notes.txt to me`
- 443 · `set owner of my draft.md to me`
- 444 · `set owner of .cache to me`
- 445 · `set owner of server.py to me`
- 467 · `what are my options`
- 478 · `which shell am I using`
- 479 · `list environment variables`
- 480 · `show my IP address`
- 482 · `run tests and save output`
- 483 · `show git status`
- 484 · `undo last commit`
- 485 · `find recent downloads`
- 491 · `display $HOME`
- 495 · `list files then delete them`
- 496 · `run a subshell`
