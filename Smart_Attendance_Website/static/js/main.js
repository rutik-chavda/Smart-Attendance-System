
"use strict";

/* =========================================================
   SMARTATTEND - MAIN JAVASCRIPT
   LJ University
   ========================================================= */

document.addEventListener("DOMContentLoaded", () => {
    initializeRegistrationForm();
    initializePasswordToggles();
    initializeMobileNavigation();
    initializeAttendanceControls();
    initializeFlashMessages();
    initializeFormProtection();
});


/* =========================================================
   1. REGISTRATION ROLE SWITCHING
   ========================================================= */

function initializeRegistrationForm() {
    const roleSelect = document.querySelector("#role");

    const studentSection = document.querySelector("#student-fields");
    const facultySection = document.querySelector("#faculty-fields");

    if (!roleSelect) return;

    // Preselect role from URLs such as ?role=student or ?role=faculty.
    const requestedRole = new URLSearchParams(window.location.search)
        .get("role");

    if (
        ["student", "faculty"].includes(requestedRole) &&
        Array.from(roleSelect.options).some(
            option => option.value === requestedRole
        )
    ) {
        roleSelect.value = requestedRole;
    }

    function updateRegistrationFields() {
        const selectedRole = roleSelect.value;

        const isStudent = selectedRole === "student";
        const isFaculty = selectedRole === "faculty";

        if (studentSection) {
            studentSection.hidden = !isStudent;

            studentSection
                .querySelectorAll("input, select, textarea")
                .forEach(field => {
                    field.disabled = !isStudent;

                    if (field.dataset.required === "true") {
                        field.required = isStudent;
                    }
                });
        }

        if (facultySection) {
            facultySection.hidden = !isFaculty;

            facultySection
                .querySelectorAll("input, select, textarea")
                .forEach(field => {
                    field.disabled = !isFaculty;

                    if (field.dataset.required === "true") {
                        field.required = isFaculty;
                    }
                });
        }
    }

    roleSelect.addEventListener("change", updateRegistrationFields);

    updateRegistrationFields();
}


/* =========================================================
   2. PASSWORD VISIBILITY TOGGLE
   ========================================================= */

function initializePasswordToggles() {
    const toggleButtons = document.querySelectorAll(
        "[data-toggle-password]"
    );

    toggleButtons.forEach(button => {
        button.addEventListener("click", () => {
            const targetId = button.dataset.togglePassword;
            const passwordInput = document.getElementById(targetId);

            if (!passwordInput) return;

            const isPassword = passwordInput.type === "password";

            passwordInput.type = isPassword ? "text" : "password";

            button.textContent = isPassword ? "Hide" : "Show";

            button.setAttribute(
                "aria-label",
                isPassword ? "Hide password" : "Show password"
            );

            button.setAttribute(
                "aria-pressed",
                String(isPassword)
            );
        });
    });
}


/* =========================================================
   3. MOBILE NAVIGATION
   ========================================================= */

function initializeMobileNavigation() {
    const menuButton = document.querySelector(
        "[data-mobile-menu-toggle]"
    );

    const navigation = document.querySelector(
        "[data-mobile-navigation]"
    );

    if (!menuButton || !navigation) return;

    menuButton.addEventListener("click", () => {
        const isOpen = navigation.classList.toggle("is-open");

        menuButton.setAttribute(
            "aria-expanded",
            String(isOpen)
        );
    });

    navigation.querySelectorAll("a").forEach(link => {
        link.addEventListener("click", () => {
            navigation.classList.remove("is-open");

            menuButton.setAttribute("aria-expanded", "false");
        });
    });
}


/* =========================================================
   4. MANUAL ATTENDANCE CONTROLS
   ========================================================= */

function initializeAttendanceControls() {
    const checkboxes = Array.from(
        document.querySelectorAll(".student-present-checkbox")
    );

    const selectAllButton = document.querySelector(
        "#selectAllPresent"
    );

    const clearButton = document.querySelector(
        "#clearAttendance"
    );

    const presentCount = document.querySelector(
        "#presentCount"
    );

    if (!checkboxes.length) return;

    function updatePresentCount() {
        const selectedCount = checkboxes.filter(
            checkbox => checkbox.checked
        ).length;

        if (presentCount) {
            presentCount.textContent = String(selectedCount);
        }
    }

    if (selectAllButton) {
        selectAllButton.addEventListener("click", () => {
            checkboxes.forEach(checkbox => {
                checkbox.checked = true;
            });

            updatePresentCount();
        });
    }

    if (clearButton) {
        clearButton.addEventListener("click", () => {
            checkboxes.forEach(checkbox => {
                checkbox.checked = false;
            });

            updatePresentCount();
        });
    }

    checkboxes.forEach(checkbox => {
        checkbox.addEventListener(
            "change",
            updatePresentCount
        );
    });

    updatePresentCount();
}


/* =========================================================
   5. FLASH MESSAGE AUTO DISMISS
   ========================================================= */

function initializeFlashMessages() {
    const flashMessages = document.querySelectorAll(
        ".flash-message"
    );

    flashMessages.forEach(message => {
        const closeButton = message.querySelector(
            "[data-dismiss-flash]"
        );

        if (closeButton) {
            closeButton.addEventListener("click", () => {
                message.remove();
            });
        }

        window.setTimeout(() => {
            if (!message.isConnected) return;

            message.classList.add("flash-message-hidden");

            window.setTimeout(() => {
                if (message.isConnected) {
                    message.remove();
                }
            }, 350);

        }, 6000);
    });
}


/* =========================================================
   6. FORM SUBMISSION PROTECTION
   Prevent accidental duplicate submissions.
   ========================================================= */

function initializeFormProtection() {
    const protectedForms = document.querySelectorAll(
        "form[data-prevent-double-submit]"
    );

    protectedForms.forEach(form => {
        form.addEventListener("submit", () => {
            if (!form.checkValidity()) return;

            const submitButton = form.querySelector(
                'button[type="submit"], input[type="submit"]'
            );

            if (!submitButton) return;

            if (submitButton.dataset.submitting === "true") {
                return;
            }

            submitButton.dataset.submitting = "true";
            submitButton.disabled = true;

            if (submitButton.tagName === "INPUT") {
                submitButton.dataset.originalText =
                    submitButton.value;

                submitButton.value = "Please wait...";
            } else {
                submitButton.dataset.originalText =
                    submitButton.textContent;

                submitButton.textContent = "Please wait...";
            }
        });
    });
}
