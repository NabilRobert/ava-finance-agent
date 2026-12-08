// Indonesian, the first language: every message, from its seven files.
import activity from './activity'
import agreement from './agreement'
import app from './app'
import home from './home'
import pages from './pages'
import records from './records'
import setup from './setup'

export default { ...app, ...home, ...pages, ...records, ...activity, ...agreement, ...setup }
