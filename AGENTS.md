# Repository Guidelines

## Project structure and development

This workspace starts with this guide. Source code, tests, assets, and build tooling have no established locations yet. When introducing the first implementation, document its entry point, directory layout, and exact local run, build, and test commands in `README.md`. Include the working directory for any command that must run outside the project root.

## HTML files and GitHub Pages

When a user requests an HTML file, follow the publication workflow through verification.

1. Create the requested file and open it in a browser to verify the content.
2. Check the user's sign-in status on the GitHub website. If sign-in is required, open the login page, explain how to sign in, and resume after the user finishes.
3. Locate the user's HTML repository and its existing index page. If several repositories fit and the destination is unclear, ask the user to choose.
4. Upload the file and add its title and link to the index, following the existing entries' format.
5. Wait for GitHub Pages to publish. Open the public index, follow the new link, and include the verified index URL in the completion message.

## Domain deployment

For a requested domain deployment, use the supplied domain or identify the domain and environment from project configuration and documentation. Ask for clarification before deployment if either is ambiguous.

Validate the changes, commit the required source and configuration, and follow the project's branch and pull request process. Push to GitHub and monitor the pipeline until it builds the Docker image for that commit and deploys it. If it fails, inspect the logs, fix in-scope issues, and retry. Verify the requested change on the live domain and report its URL with a link to the commit or deployment run. If access or configuration blocks deployment, identify the completed step and the action needed to continue.
