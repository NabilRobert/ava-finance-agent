// Indonesian, the first language: every message, from its nine files.
import activity from './activity'
import agreement from './agreement'
import app from './app'
import home from './home'
import pages from './pages'
import range from './range'
import records from './records'
import setup from './setup'
import whatsNew from './whatsnew'

export default { ...app, ...home, ...pages, ...records, ...activity, ...agreement, ...setup, ...whatsNew, ...range }
