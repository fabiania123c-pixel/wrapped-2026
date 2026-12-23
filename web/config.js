window.CFG = {
  SUPABASE_URL: "https://mkeuptdgoimgnachftlf.supabase.co",
  SUPABASE_ANON_KEY: "sb_publishable_kSgQ1b2hDu4tyJq3eUi--g_No5ejiE6",

  // Video del gerente de cada marca (archivo dentro de la carpeta web).
  // Si una marca tiene url vacía, esa pantalla no aparece.
  VIDEOS: {
    marathon: { url: "video-ceo.mp4",      nombre: "Felipe Bayly", cargo: "GM Marathon Regional" },
    equinox:  { url: "",                   nombre: "",             cargo: "" },
    medeport: { url: "",                   nombre: "",             cargo: "" }
  },

  // Canción de cada marca (archivo dentro de la carpeta web)
  CANCIONES: { marathon: "marathon.mp3", equinox: "marathon.mp3", medeport: "marathon.mp3" }
};