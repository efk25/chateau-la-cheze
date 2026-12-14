import { defineConfig } from 'vite';

// Numéro de version propre à chaque build : ajouté aux adresses des fichiers de données et des modèles
// (/assets/…?v=…) pour que le navigateur ne garde jamais d'anciennes versions en cache.
export default defineConfig({
  define: { __VERSION__: JSON.stringify(Date.now().toString(36)) },
});
