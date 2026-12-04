import { bootstrapApplication } from "@angular/platform-browser";
import { App } from "./app/app";
import { appConfig } from "./app/app.config";

// Fonts are bundled (angular.json "styles": no runtime request to a font CDN), as in the React app.
bootstrapApplication(App, appConfig).catch((err) => console.error(err));
