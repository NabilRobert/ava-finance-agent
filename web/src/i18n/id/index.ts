// Indonesian, the first language: every message, from its fifteen files.
import activity from './activity'
import agreement from './agreement'
import app from './app'
import assetKinds from './assetKinds'
import assets from './assets'
import categories from './categories'
import highlights from './highlights'
import home from './home'
import pages from './pages'
import range from './range'
import records from './records'
import setup from './setup'
import sheet from './sheet'
import whatsapp from './whatsapp'
import whatsNew from './whatsnew'

export default {
  ...app,
  ...home,
  ...pages,
  ...records,
  ...activity,
  ...agreement,
  ...setup,
  ...whatsNew,
  ...range,
  ...highlights,
  ...categories,
  ...assets,
  ...assetKinds,
  ...sheet,
  ...whatsapp,
}
