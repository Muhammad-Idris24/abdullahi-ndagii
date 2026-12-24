# CMS Setup — Pages CMS

Content is edited in [Pages CMS](https://pagescms.org), a hosted editor that saves straight to this GitHub repository.
There is no server, OAuth app, or Cloudflare Worker to maintain.

**Dashboard:** https://app.pagescms.org/github/Muhammad-Idris24/abdullahi-ndagii/main
(`/admin/` on the live site redirects there.)

---

## How it works

1. An editor saves an entry in Pages CMS.
2. Pages CMS commits the change to the `main` branch.
3. GitHub Actions validates the content, rebuilds the site and PDFs, and deploys.

The forms are defined by [`.pages.yml`](../.pages.yml) at the root of the repository. Pages CMS reads it from the branch you are editing, so the forms appear once that file is on `main`.

---

## Connecting the repository

This is done once by the repository owner.

1. Sign in at https://app.pagescms.org with GitHub.
2. Install the Pages CMS GitHub App and give it access to `abdullahi-ndagii`.
3. Open the project. The sidebar should list Artworks, Projects / Series, Exhibitions, Artist Profile, CV, Site Settings and Images.

---

## Adding collaborators

Collaborators do **not** need a GitHub account or access to the repository.

1. Sign in with a GitHub account that has write access to the repository.
2. Open the project → **Collaborators** → **Invite collaborator**.
3. Enter their email address. They must sign in with that same address.

Collaborators can create, edit and delete content and images. They cannot change `.pages.yml` or invite others.

---

## Changing the forms

Edit `.pages.yml` ([reference](https://pagescms.org/docs/configuration/)). Points specific to this project:

- **Image paths have no leading slash.** `output: images` saves `images/artworks/umbra.jpeg`, which is what the templates and validator expect. `/images/...` would fail validation.
- **Filenames use `{fields.slug}`.** In Pages CMS a bare `{slug}` means the title.
- **Keep `required` in step with `src/validate.py`.** Blank optional fields are left out of new files, and the validator stops the deploy if a required one is missing.
- **`settings.content.merge` must stay on.** Without it, saving Site Settings deletes keys that have no form field, such as `theme` and `language`.

---

## Troubleshooting

| Symptom | Likely fix |
|---------|------------|
| No content types in the sidebar | `.pages.yml` is not on the branch you have open, or it has an error. Check the Configuration page in Pages CMS. |
| Collaborator cannot open the project | They signed in with a different address from the one invited. |
| Saved, but the live site has not changed | Wait about 3 minutes, then check the repository's **Actions** tab. A red X means validation failed, and the log names the entry and field. |
| "references unknown artwork" in the build log | An artwork was deleted, or its slug changed, while a project still lists it. Update the project. |
