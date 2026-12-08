import { Component } from "@angular/core";
import { RouterOutlet } from "@angular/router";

/* The app's frame: the router alone (the Claim Audit System prototype shows no loading page). */
@Component({
  selector: "app-root",
  imports: [RouterOutlet],
  template: `<router-outlet />`,
})
export class App {}
