/*
 * This file is part of the Buildings and Habitats object Model (BHoM)
 * Copyright (c) 2015 - 2027, the respective contributors. All rights reserved.
 *
 * Each contributor holds copyright over their respective contributions.
 * The project versioning (Git) records all such contribution source information.
 *
 *
 * The BHoM is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Lesser General Public License as published by
 * the Free Software Foundation, either version 3.0 of the License, or
 * (at your option) any later version.
 *
 * The BHoM is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
 * GNU Lesser General Public License for more details.
 *
 * You should have received a copy of the GNU Lesser General Public License
 * along with this code. If not, see <https://www.gnu.org/licenses/lgpl-3.0.html>.
 */

using System.Text.RegularExpressions;

namespace BH.Engine.Adapters.RFEM6
{
    public static partial class Query
    {
        /***************************************************/
        /**** Private Fields                            ****/
        /***************************************************/

        // RFEM parametric flat bar: FLAT breadth/thickness/H, for example FLAT 90/5/H.
        private static readonly Regex RfemFlatSectionName = new Regex(
            @"^FLAT\s+(?<width>" + RfemMillimetreNumber + @")\s*/\s*(?<thickness>" + RfemMillimetreNumber + @")\s*/\s*(?<hotCold>[HC])\s*$",
            RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);

        /***************************************************/
        /**** Internal Methods                          ****/
        /***************************************************/

        // Adapter-only helper: out parameters are not UI-friendly, so this stays internal.
        internal static bool TryParseRfemFlatSectionName(
            string rfemSectionName,
            out double width,
            out double thickness)
        {
            width = 0;
            thickness = 0;

            if (string.IsNullOrWhiteSpace(rfemSectionName))
                return false;

            Match match = RfemFlatSectionName.Match(RfemNameStem(rfemSectionName));
            if (!match.Success)
                return false;

            return TryParseMillimetres(match.Groups["width"].Value, out width)
                && TryParseMillimetres(match.Groups["thickness"].Value, out thickness)
                && thickness > 0
                && width > 0;
        }

        /***************************************************/
    }
}

