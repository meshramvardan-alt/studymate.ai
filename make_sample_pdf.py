"""Creates a small sample PDF (original notes on C programming) for testing.

Run:  python scripts/make_sample_pdf.py
Output: sample_data/programming_in_c_notes.pdf
"""

from __future__ import annotations

from pathlib import Path

import pymupdf

OUTPUT = Path(__file__).resolve().parent.parent / "sample_data" / "programming_in_c_notes.pdf"

PAGES = [
    (
        "Programming in C - Quick Notes (Sample)",
        """Chapter 1: Variables and Data Types

A variable is a named place in memory that stores a value. In C you must declare the
type of a variable before you use it.

Common data types:
- int    : whole numbers, for example int age = 18;
- float  : decimal numbers with single precision, for example float price = 9.5f;
- double : decimal numbers with double precision.
- char   : a single character, for example char grade = 'A';

Rules for naming variables:
1. A name can contain letters, digits and underscore.
2. It must not start with a digit.
3. C keywords such as int, for and while cannot be used as names.
4. C is case sensitive, so Total and total are two different variables.

Operators:
Arithmetic operators are +, -, *, / and % (remainder). Relational operators are ==, !=, <, >,
<= and >=. Logical operators are && (AND), || (OR) and ! (NOT).""",
    ),
    (
        "Chapter 2: Loops",
        """A loop repeats a block of code. C has three loops.

1. for loop - best when you know how many times to repeat.
   for (int i = 1; i <= 5; i++) { printf("%d\\n", i); }
   It has three parts: initialisation, condition and update.

2. while loop - checks the condition first, then runs the body.
   int n = 3;
   while (n > 0) { printf("%d\\n", n); n--; }
   If the condition is false at the start, the body never runs.

3. do-while loop - runs the body once first, then checks the condition.
   int x = 10;
   do { printf("%d\\n", x); x++; } while (x < 5);
   This prints 10 once, because the body always runs at least one time.

Difference between while and do-while: a while loop is an entry-controlled loop (condition is
checked before the body). A do-while loop is an exit-controlled loop (condition is checked
after the body), so it executes at least once.

The break statement leaves a loop immediately. The continue statement skips the rest of the
current round and jumps to the next one.""",
    ),
    (
        "Chapter 3: Arrays",
        """An array stores many values of the same type in continuous memory locations.

Declaration: int marks[5];   creates room for 5 integers.
Initialisation: int marks[5] = {70, 82, 91, 64, 77};

Array indexing starts at 0. So marks[0] is the first element and marks[4] is the last one.
Accessing marks[5] is an error because it is outside the array (undefined behaviour).

Example: sum of all elements
   int sum = 0;
   for (int i = 0; i < 5; i++) { sum = sum + marks[i]; }

A string in C is an array of characters that ends with the null character '\\0'.
For example, char name[6] = "Vidya"; uses 6 bytes: five letters and the null character.""",
    ),
    (
        "Chapter 4: Pointers",
        """A pointer is a variable that stores the memory address of another variable.

Declaration: int *p;   means p can hold the address of an int.
The address-of operator & gives the address of a variable.
The dereference operator * gives the value stored at an address.

Example:
   int a = 10;
   int *p = &a;        /* p now holds the address of a */
   printf("%d", *p);   /* prints 10 */
   *p = 25;            /* changes a to 25 */

Why do we use pointers?
1. To change the value of a variable inside a function (call by reference).
2. To work with arrays and strings efficiently.
3. To create dynamic memory using malloc() and free().

A pointer that does not point anywhere should be set to NULL. Using a pointer before giving it
a valid address is a very common mistake and can crash the program.""",
    ),
]


def build(output: Path = OUTPUT) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open()
    for title, body in PAGES:
        page = doc.new_page()  # A4 size by default
        page.insert_textbox(pymupdf.Rect(50, 45, 545, 90), title, fontsize=17, fontname="helv", color=(0.25, 0.1, 0.55))
        leftover = page.insert_textbox(pymupdf.Rect(50, 95, 545, 800), body, fontsize=10.5, fontname="helv")
        if leftover < 0:
            raise RuntimeError(f"Text did not fit on the page '{title}'")
    doc.save(output)
    doc.close()
    return output


if __name__ == "__main__":
    print(f"Created {build()}")
