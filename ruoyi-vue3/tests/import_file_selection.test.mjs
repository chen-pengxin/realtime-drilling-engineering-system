import test from 'node:test'
import assert from 'node:assert/strict'
import { mergeImportFiles, importSelectionTree, selectedImportFiles } from '../src/utils/importFileSelection.js'

const file = (path, size=10) => ({ name:path.split('/').at(-1), webkitRelativePath:path, size, lastModified:1 })

test('same-named well files in separate folders remain independent and mixed selections retain their paths', () => {
  const files=[file('区块/井1/设计.docx'),file('区块/井1/实钻.xlsx'),file('区块/井2/设计.docx'),file('区块/井2/实钻.xlsx')]
  const [root]=importSelectionTree(files)
  assert.equal(root.fileCount,4)
  assert.deepEqual(root.children.map(n=>[n.label,n.fileCount]),[['井1',2],['井2',2]])
  assert.deepEqual(selectedImportFiles(files,['file:0','file:1','file:3']),[files[0],files[1],files[3]])
})

test('adding folders retains prior selections and removes only identical duplicates or hidden files', () => {
  const first=file('A/井1/设计.docx'), second=file('B/井2/设计.docx')
  const files=mergeImportFiles([first],[first,second,file('A/.cache/临时.xlsx'),file('A/.DS_Store')])
  assert.deepEqual(files,[first,second])
  assert.deepEqual(selectedImportFiles(files,['file:0']),[first])
  assert.deepEqual(selectedImportFiles(files,[]),[])
  assert.equal(mergeImportFiles(files,[file('A/井1/设计.docx',20)]).length,3)
})

test('a 300-well batch preserves all 600 selected source files', () => {
  const files=Array.from({length:300},(_,i)=>[file(`区块/井${i}/设计.docx`),file(`区块/井${i}/实钻.xlsx`)]).flat()
  const merged=mergeImportFiles([],files),[root]=importSelectionTree(merged)
  assert.equal(root.children.length,300)
  assert.equal(root.fileCount,600)
  assert.deepEqual(selectedImportFiles(merged,merged.map((_,i)=>'file:'+i)),files)
})
