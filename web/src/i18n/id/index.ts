// Indonesian, the first language: every message, from its twenty files.
import about from './about'
import activity from './activity'
import adminPeople from './adminPeople'
import agreement from './agreement'
import announcements from './announcements'
import app from './app'
import assetKinds from './assetKinds'
import assets from './assets'
import bell from './bell'
import categories from './categories'
import email from './email'
import highlights from './highlights'
import home from './home'
import pages from './pages'
import payments from './payments'
import plan from './plan'
import range from './range'
import records from './records'
import report from './report'
import reports from './reports'
import setup from './setup'
import sheet from './sheet'
import whatsapp from './whatsapp'
import whatsNew from './whatsnew'

export default {
  ...app,
  ...home,
  ...pages,
  ...about,
  ...records,
  ...activity,
  ...agreement,
  ...setup,
  ...whatsNew,
  ...range,
  ...highlights,
  ...categories,
  ...email,
  ...assets,
  ...assetKinds,
  ...sheet,
  ...plan,
  ...payments,
  ...announcements,
  ...whatsapp,
  ...adminPeople,
  ...report,
  ...reports,
  ...bell,
}
