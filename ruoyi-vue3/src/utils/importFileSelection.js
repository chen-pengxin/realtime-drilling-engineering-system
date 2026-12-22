export const importFilePath = file => file.webkitRelativePath || file.name

export function mergeImportFiles(existing, incoming) {
  const key = file => JSON.stringify([importFilePath(file), file.size, file.lastModified])
  const files = [...existing], seen = new Set(files.map(key))
  for (const file of incoming) {
    if (!file || file.size < 0 || importFilePath(file).split('/').some(part => part.startsWith('.'))) continue
    const identity = key(file)
    if (!seen.has(identity)) { files.push(file); seen.add(identity) }
  }
  return files
}

export function importSelectionTree(files) {
  const roots = [], folders = new Map()
  files.forEach((file, index) => {
    const parts = importFilePath(file).split('/'), name = parts.pop()
    let children = roots, path = ''
    for (const part of parts) {
      path += '/' + part
      if (!folders.has(path)) {
        const folder = { id: 'folder:' + path, label: part, children: [], fileCount: 0 }
        folders.set(path, folder); children.push(folder)
      }
      const folder = folders.get(path)
      folder.fileCount++; children = folder.children
    }
    children.push({ id: 'file:' + index, label: name, fileIndex: index })
  })
  return roots
}

export function selectedImportFiles(files, checkedLeafKeys) {
  const selected = new Set(checkedLeafKeys)
  return files.filter((_, index) => selected.has('file:' + index))
}
