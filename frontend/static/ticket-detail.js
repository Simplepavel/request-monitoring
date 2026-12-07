(() => {
    const dialog = document.getElementById("return-ticket-dialog");
    const openButton = document.getElementById("return-ticket-button");
    const cancelButton = document.getElementById("cancel-return-button");
    const form = document.getElementById("return-ticket-form");
    const comment = document.getElementById("return-comment");
    const error = document.getElementById("return-comment-error");

    if (!dialog || !openButton || !cancelButton || !form || !comment || !error) {
        return;
    }

    function openDialog() {
        if (!dialog.open) {
            dialog.showModal();
            document.documentElement.classList.add("ticket-dialog-open");
        }
        comment.focus();
    }

    function clearError() {
        error.hidden = true;
        comment.removeAttribute("aria-invalid");
        comment.setAttribute("aria-describedby", "return-comment-note");
    }

    openButton.addEventListener("click", openDialog);
    cancelButton.addEventListener("click", () => dialog.close());

    dialog.addEventListener("close", () => {
        document.documentElement.classList.remove("ticket-dialog-open");
        openButton.focus();
    });

    form.addEventListener("submit", (event) => {
        if (!comment.value.trim()) {
            event.preventDefault();
            error.hidden = false;
            comment.setAttribute("aria-invalid", "true");
            comment.setAttribute("aria-describedby", "return-comment-note return-comment-error");
            comment.focus();
            return;
        }
        comment.value = comment.value.trim();
        clearError();
    });

    comment.addEventListener("input", () => {
        if (comment.value.trim()) {
            clearError();
        }
    });

    if (dialog.dataset.openOnLoad === "true") {
        openDialog();
    }
})();
