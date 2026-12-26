// Everything about the project itself. A value in [brackets] still has to be filled in before going online.
const team = {
  lead: { name: "Dr. Adel Arezki", link: "https://x.com/Adel_Arezki_" },
  collaborator: { name: "Dr. Iman Sadri", link: "https://www.linkedin.com/in/sadri-iman/" },
  tech: { name: "Samy Arezki", link: "https://x.com/_4my5" },
};
export const site = {
  name: "déjàvuproject",
  url: "https://dejavuproject.org",
  team,
  /** Where "Contact us" leads: corrections, replies and removal requests. */
  contact: "mailto:adel.arezki@hotmail.fr",
  /** The source code and the data, which are not downloadable from the site itself. */
  repo: "https://github.com/samoula007/dejavu",
  /** The paper or preprint to cite, once there is one. Shown at the foot of the colophon. */
  citation: null as string | null,
  /** Address of the registered protocol, or null to leave it out. */
  protocol: null as string | null,
  /** Keep false until the content is ready for the public. While false, search engines are asked to stay away. */
  allowSearchEngines: false,
};
