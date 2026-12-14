// Adresse d'un fichier de /public avec le numéro de version du build (évite les anciennes versions en cache)
export const asset = (path) => `${path}?v=${typeof __VERSION__ !== 'undefined' ? __VERSION__ : 'dev'}`;
